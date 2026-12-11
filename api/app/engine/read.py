"""Read side of the incidents tables: every function takes `as_of` and shows only what had happened by then.

Status is derived from timestamps, counts and value from findings with found_at <= as_of; nothing is stored per
moment, so time travel is a filter.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import psycopg

from app.agent.service import latest_diagnosis
from app.constants import SIM_END
from app.delivery.service import deliveries_for
from app.pipeline.source import load_snapshot
from app.pipeline.trace import ItemTrace, to_summary, trace_all
from app.schemas import (
    CutCondition,
    EventSummary,
    IncidentDetail,
    IncidentStatus,
    IncidentSummary,
    SlaStatus,
    TimelineEntry,
)

_SELECT = """
SELECT i.*, COALESCE(f.n, 0) AS n, COALESCE(f.v, 0) AS v
FROM incidents i
LEFT JOIN LATERAL (
  SELECT count(*) AS n, sum(value_usd) AS v FROM incident_findings WHERE incident_id = i.incident_id AND found_at <= %(a)s
) f ON true
WHERE i.opened_at <= %(a)s {where}
ORDER BY i.opened_at, i.incident_id
"""


def derive_status(row: dict, as_of: datetime) -> IncidentStatus:
    if row["resolved_at"] and row["resolved_at"] <= as_of:
        until = row.get("monitoring_until")
        if until is None:
            return "resolved"  # no prevention check is live for this incident
        return "monitoring" if as_of < until else "archived"
    if row["acknowledged_at"] and row["acknowledged_at"] <= as_of:
        return "acknowledged"
    return "open"


def sla_status(row: dict, as_of: datetime) -> SlaStatus:
    ack_due = row["opened_at"] + timedelta(hours=row["sla_ack_hours"])
    res_due = row["opened_at"] + timedelta(hours=row["sla_resolve_hours"])
    ack_at = row["acknowledged_at"] if row["acknowledged_at"] and row["acknowledged_at"] <= as_of else None
    res_at = row["resolved_at"] if row["resolved_at"] and row["resolved_at"] <= as_of else None
    return SlaStatus(
        ack_due_at=ack_due,
        resolve_due_at=res_due,
        ack_breached=(ack_at or as_of) > ack_due,
        resolve_breached=(res_at or as_of) > res_due,
    )


def _summary(row: dict, as_of: datetime) -> IncidentSummary:
    status = derive_status(row, as_of)
    ack_at = row["acknowledged_at"] if row["acknowledged_at"] and row["acknowledged_at"] <= as_of else None
    res_at = row["resolved_at"] if row["resolved_at"] and row["resolved_at"] <= as_of else None
    return IncidentSummary(
        incident_id=row["incident_id"],
        cause_id=row["cause_id"],
        entity_key=row["entity_key"],
        step=row["step"],
        title=row["title"],
        kind=row["kind"],
        check_id=row["check_id"],
        severity=row["severity"],
        status=status,
        opened_at=row["opened_at"],
        acknowledged_at=ack_at,
        acknowledged_by=row["acknowledged_by"] if ack_at else None,
        resolved_at=res_at,
        resolved_by=row["resolved_by"] if res_at else None,
        monitoring_until=row["monitoring_until"] if res_at else None,
        affected_count=row["n"],
        value_at_stake_usd=float(row["v"]),
        sla=sla_status(row, as_of),
    )


def list_incidents(
    conn: psycopg.Connection, as_of: datetime, status: IncidentStatus | None = None
) -> list[IncidentSummary]:
    rows = conn.execute(_SELECT.format(where=""), {"a": as_of}).fetchall()
    out = [_summary(r, as_of) for r in rows]
    return [s for s in out if status is None or s.status == status]


def incident_index(conn: psycopg.Connection, as_of: datetime) -> dict[str, list[tuple[str, str]]]:
    """item_id -> [(cause_id, incident_id)] for incidents that exist at as_of."""
    out: dict[str, list[tuple[str, str]]] = {}
    for r in conn.execute(
        """SELECT f.item_id, i.cause_id, i.incident_id FROM incident_findings f JOIN incidents i USING (incident_id)
           WHERE f.found_at <= %(a)s AND i.opened_at <= %(a)s ORDER BY i.opened_at""",
        {"a": as_of},
    ):
        out.setdefault(r["item_id"], []).append((r["cause_id"], r["incident_id"]))
    return out


def incident_for(trace: ItemTrace, index: dict[str, list[tuple[str, str]]]) -> str | None:
    """The incident that explains the item's verdict: the one of its first failed step's cause, else any."""
    rows = index.get(trace.item.item_id, [])
    for cause, iid in rows:
        if cause == trace.cause_id:
            return iid
    return rows[0][1] if rows else None


def incident_ids_for(trace: ItemTrace, index: dict[str, list[tuple[str, str]]]) -> list[str]:
    """Every incident, in any status, whose findings include the item, in opening order."""
    return list(dict.fromkeys(iid for _, iid in index.get(trace.item.item_id, [])))


def incident_summary(conn: psycopg.Connection, incident_id: str, as_of: datetime) -> IncidentSummary | None:
    row = conn.execute(
        _SELECT.format(where="AND i.incident_id = %(id)s"), {"a": as_of, "id": incident_id}
    ).fetchone()
    return _summary(row, as_of) if row else None


def frontier(conn: psycopg.Connection) -> datetime:
    """Default `as_of` of every read endpoint: the furthest virtual time the engine has processed."""
    row = conn.execute("SELECT frontier FROM sim_state WHERE id = 1").fetchone()
    return row["frontier"] if row else SIM_END


def incident_scope(conn: psycopg.Connection, incident_id: str, as_of: datetime, snap=None):
    """Seeded mode has no proposal, so the pattern comes from the incident's own findings: S3's cut search on
    the feature table with the incident's affected items as the positive label. The best pure cut, or None.
    Learning mode keeps the proposal's scope; nothing is written."""
    from app.config import get_settings

    if get_settings().detection_mode != "seeded":
        return None
    from app.learning.cuts import build_feature_table, search_cuts

    affected = {
        r["item_id"]
        for r in conn.execute(
            "SELECT item_id FROM incident_findings WHERE incident_id = %s AND found_at <= %s",
            (incident_id, as_of),
        )
    }
    if not affected:
        return None
    snap = snap or load_snapshot(conn, as_of)
    rows = build_feature_table(snap)
    for r in rows:
        r["unexplained"] = r["item_id"] in affected
        r["judged"] = r["judged"] or r["unexplained"]
    result = search_cuts(rows)
    if not result.cuts:
        return None
    best = result.cuts[0].cut
    if len(best.conditions) != 1:
        return best
    # One cause can sit in several values of one column (two v2 forms): the search finds each as its own pure
    # cut, so they are joined into one condition listing the values.
    dim = best.conditions[0].dimension
    same = [c.cut for c in result.cuts if len(c.cut.conditions) == 1 and c.cut.conditions[0].dimension == dim]
    if len(same) == 1:
        return best
    support, total = sum(c.support for c in same), sum(c.total for c in same)
    return best.model_copy(
        update={
            "conditions": [
                CutCondition(dimension=dim, value=", ".join(sorted(c.conditions[0].value for c in same)))
            ],
            "support": support,
            "total": total,
            "purity": round(support / total, 4),
            "starts_at": min(c.starts_at for c in same if c.starts_at),
            "chance_matches": max(c.chance_matches for c in same),
        }
    )


def incident_detail(
    conn: psycopg.Connection, incident_id: str, as_of: datetime, *, diagnosis=None
) -> IncidentDetail | None:
    row = conn.execute(
        _SELECT.format(where="AND i.incident_id = %(id)s"), {"a": as_of, "id": incident_id}
    ).fetchone()
    if row is None:
        return None
    summary = _summary(row, as_of)
    events = conn.execute(
        "SELECT at, kind, detail FROM incident_events WHERE incident_id = %s AND at <= %s ORDER BY at, event_id",
        (incident_id, as_of),
    ).fetchall()
    if diagnosis is None and any(e["kind"] == "diagnosed" for e in events):
        diagnosis = latest_diagnosis(conn, incident_id)
    ids = [
        r["item_id"]
        for r in conn.execute(
            "SELECT item_id FROM incident_findings WHERE incident_id = %s AND found_at <= %s ORDER BY found_at, item_id LIMIT 10",
            (incident_id, as_of),
        )
    ]
    sample: list[EventSummary] = []
    snap = load_snapshot(conn, as_of) if ids else None
    if ids:
        traces = trace_all(snap)
        index = incident_index(conn, as_of)
        sample = [
            to_summary(traces[i], incident_for(traces[i], index), incident_ids_for(traces[i], index))
            for i in ids
            if i in traces
        ]
    from app.learning.store import proposal_id_for_incident

    return IncidentDetail(
        **summary.model_dump(),
        diagnosis=diagnosis,
        proposal_id=proposal_id_for_incident(conn, incident_id, as_of),
        scope=incident_scope(conn, incident_id, as_of, snap),
        sample_items=sample,
        deliveries=deliveries_for(conn, incident_id, as_of),
        timeline=[TimelineEntry(at=e["at"], kind=e["kind"], detail=e["detail"]) for e in events],
    )
