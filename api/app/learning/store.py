"""Storage and read side of checks and proposals (SPEC 12). Time travel is a filter here too: a proposal, a decision
or a confirmation is visible only from the virtual moment it happened."""

from __future__ import annotations

from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from app.schemas import Check, MonitoringStatus, Proposal, ProposalPart

MONITORING_DAYS = 30


def _next(conn: psycopg.Connection, table: str, col: str, prefix: str) -> str:
    n = conn.execute(
        f"SELECT COALESCE(max(substring({col} from '^{prefix}-([0-9]+)$')::int), 0) AS n FROM {table}"
    ).fetchone()["n"]
    return f"{prefix}-{n + 1:03d}"


def next_check_id(conn: psycopg.Connection) -> str:
    return _next(conn, "checks", "check_id", "CHK")


def next_proposal_id(conn: psycopg.Connection) -> str:
    return _next(conn, "proposals", "proposal_id", "PRP")


def save(conn: psycopg.Connection, prop: Proposal) -> None:
    """Insert a new proposal and, when it carries one, its check (status `proposed`)."""
    if prop.check is not None:
        c = prop.check
        conn.execute(
            """INSERT INTO checks (check_id, name, template, params, status, active_from, proposal_id, created_at)
               VALUES (%s,%s,%s,%s,'proposed',NULL,%s,%s)""",
            (c.check_id, c.name, c.template, Jsonb(c.params), prop.proposal_id, prop.created_at),
        )
    conn.execute(
        "INSERT INTO proposals (proposal_id, incident_id, created_at, status, body) VALUES (%s,%s,%s,'proposed',%s)",
        (prop.proposal_id, prop.incident_id, prop.created_at, Jsonb(prop.model_dump(mode="json"))),
    )


def update_body(conn: psycopg.Connection, proposal_id: str, body: dict, **cols) -> None:
    sets = ["body = %s"] + [f"{k} = %s" for k in cols]
    conn.execute(
        f"UPDATE proposals SET {', '.join(sets)} WHERE proposal_id = %s",
        (Jsonb(body), *cols.values(), proposal_id),
    )


PARTS = ("prevention", "fix")


def part_names(body: dict) -> list[str]:
    """The decidable parts of a proposal; one without parts (a person takes over) is decided as a whole."""
    return [p for p in PARTS if body.get(p)] or ["proposal"]


def decisions(row: dict) -> dict[str, dict]:
    """Per-part decisions of a proposal: {part: {verdict, at, by, reason}}, `at` as a datetime."""
    body = row["body"]
    raw = body.get("decisions")
    if raw is None and row.get("decided_at") is not None:  # a proposal decided as a whole
        raw = {
            p: {
                "verdict": "rejected" if row["status"] == "rejected" else "approved",
                "at": row["decided_at"].isoformat(),
                "by": row["decided_by"],
                "reason": row["reject_reason"],
            }
            for p in part_names(body)
        }
    return {
        p: {**d, "at": datetime.fromisoformat(d["at"]) if isinstance(d["at"], str) else d["at"]}
        for p, d in (raw or {}).items()
    }


def settle(row: dict) -> dict:
    """Row-level columns derived from the part decisions: status, decided_by/at, reject_reason."""
    ds = decisions(row)
    parts = part_names(row["body"])
    if any(p not in ds for p in parts):
        return {"status": "proposed", "decided_by": None, "decided_at": None, "reject_reason": None}
    last = max((ds[p] for p in parts), key=lambda d: d["at"])
    rej = sorted((ds[p] for p in parts if ds[p]["verdict"] == "rejected"), key=lambda d: d["at"])
    return {
        "status": "rejected" if len(rej) == len(parts) else "approved",
        "decided_by": last["by"],
        "decided_at": last["at"],
        "reject_reason": rej[-1]["reason"] if rej else None,
    }


def _part_at(part: dict | None, d: dict | None, as_of: datetime) -> ProposalPart | None:
    """A part as it stood at as_of, from its decision (if visible) and its own done_at."""
    if part is None:
        return None
    p = ProposalPart.model_validate(part)
    if d is None or d["at"] > as_of:
        return p.model_copy(update={"status": "proposed", "done_by": None, "done_at": None})
    if d["verdict"] == "rejected":
        return p.model_copy(update={"status": "rejected", "done_by": None, "done_at": None})
    if p.status == "confirmed" and p.done_at is not None and p.done_at <= as_of:
        return p
    if p.owner == "internal":
        return p.model_copy(update={"status": "applied", "done_by": d["by"], "done_at": d["at"]})
    return p.model_copy(update={"status": "awaiting_confirmation", "done_by": None, "done_at": None})


def view(conn: psycopg.Connection, row: dict, as_of: datetime) -> Proposal | None:
    if row["created_at"] > as_of:
        return None
    body = row["body"]
    prop = Proposal.model_validate(body)
    ds = decisions(row)
    prop.prevention = _part_at(body.get("prevention"), ds.get("prevention"), as_of)
    prop.fix = _part_at(body.get("fix"), ds.get("fix"), as_of)
    shown = {p: d for p, d in ds.items() if d["at"] <= as_of}
    parts = part_names(body)
    if all(p in shown for p in parts):
        verdicts = [shown[p]["verdict"] for p in parts]
        prop.status = "rejected" if all(v == "rejected" for v in verdicts) else "approved"
        last = max((shown[p] for p in parts), key=lambda d: d["at"])
        prop.decided_by, prop.decided_at = last["by"], last["at"]
        rej = sorted((shown[p] for p in parts if shown[p]["verdict"] == "rejected"), key=lambda d: d["at"])
        prop.reject_reason = rej[-1]["reason"] if rej else None
    else:
        prop.status, prop.decided_by, prop.decided_at, prop.reject_reason = "proposed", None, None, None
    if prop.check is not None:
        c = conn.execute("SELECT * FROM checks WHERE check_id = %s", (prop.check.check_id,)).fetchone()
        live = c is not None and c["active_from"] is not None and c["active_from"] <= as_of
        prop.check = prop.check.model_copy(
            update={
                "status": "active" if live else "proposed",
                "active_from": c["active_from"] if live else None,
                "proposal_id": prop.proposal_id,
            }
        )
    prop.monitoring = monitoring(conn, prop, as_of)
    return prop


def monitoring(conn: psycopg.Connection, prop: Proposal, as_of: datetime) -> MonitoringStatus | None:
    if not prop.incident_id or prop.fix is None or prop.fix.status != "confirmed" or prop.check is None:
        return None
    days = conn.execute(
        "SELECT count(*) n FROM incident_events WHERE incident_id = %s AND kind = 'monitoring_day' AND at <= %s",
        (prop.incident_id, as_of),
    ).fetchone()["n"]
    breaches = conn.execute(
        "SELECT count(*) n FROM incidents WHERE kind = 'prevention_breach' AND check_id = %s AND opened_at <= %s",
        (prop.check.check_id, as_of),
    ).fetchone()["n"]
    return MonitoringStatus(days_total=MONITORING_DAYS, days_checked=days, breaches=breaches)


def get(conn: psycopg.Connection, proposal_id: str, as_of: datetime) -> Proposal | None:
    row = conn.execute("SELECT * FROM proposals WHERE proposal_id = %s", (proposal_id,)).fetchone()
    return view(conn, row, as_of) if row else None


def list_(
    conn: psycopg.Connection, as_of: datetime, status: str | None = None, incident_id: str | None = None
) -> list[Proposal]:
    rows = conn.execute("SELECT * FROM proposals ORDER BY created_at, proposal_id").fetchall()
    out = [p for r in rows if (p := view(conn, r, as_of)) is not None]
    return [
        p
        for p in out
        if (status is None or p.status == status) and (incident_id is None or p.incident_id == incident_id)
    ]


def proposal_id_for_incident(conn: psycopg.Connection, incident_id: str, as_of: datetime) -> str | None:
    r = conn.execute(
        "SELECT proposal_id FROM proposals WHERE incident_id = %s AND created_at <= %s", (incident_id, as_of)
    ).fetchone()
    return r["proposal_id"] if r else None


def list_checks(conn: psycopg.Connection, as_of: datetime, snap=None) -> list[Check]:
    from app.learning.catalog import TEMPLATES, run_check

    out = []
    for r in conn.execute("SELECT * FROM checks WHERE created_at <= %s ORDER BY check_id", (as_of,)):
        live = r["active_from"] is not None and r["active_from"] <= as_of
        fired = 0
        if live and snap is not None and r["template"] in TEMPLATES:
            fired = len(run_check(snap, r["template"], r["params"]))
        out.append(
            Check(
                check_id=r["check_id"],
                name=r["name"],
                template=r["template"],
                params=r["params"],
                status="active" if live else ("proposed" if r["status"] != "retired" else "retired"),
                active_from=r["active_from"] if live else None,
                proposal_id=r["proposal_id"],
                fired_count=fired,
            )
        )
    return out


__all__ = [
    "MONITORING_DAYS",
    "decisions",
    "get",
    "list_",
    "list_checks",
    "next_check_id",
    "next_proposal_id",
    "save",
    "settle",
    "view",
]
