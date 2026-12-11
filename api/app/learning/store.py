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


def _part_at(part: dict | None, as_of: datetime) -> ProposalPart | None:
    """A part as it stood at as_of: a later `done_at` means it was still waiting."""
    if part is None:
        return None
    p = ProposalPart.model_validate(part)
    if p.done_at is not None and p.done_at > as_of:
        p = p.model_copy(
            update={
                "status": "proposed" if p.owner == "internal" else "awaiting_confirmation",
                "done_by": None,
                "done_at": None,
            }
        )
    return p


def view(conn: psycopg.Connection, row: dict, as_of: datetime) -> Proposal | None:
    if row["created_at"] > as_of:
        return None
    body = row["body"]
    prop = Proposal.model_validate(body)
    decided = row["decided_at"] is not None and row["decided_at"] <= as_of
    prop.status = row["status"] if decided else "proposed"
    prop.decided_by = row["decided_by"] if decided else None
    prop.decided_at = row["decided_at"] if decided else None
    prop.reject_reason = row["reject_reason"] if decided else None
    if prop.prevention is not None:
        prop.prevention = _part_at(body.get("prevention"), as_of)
        if not decided or prop.status != "approved":
            prop.prevention = prop.prevention.model_copy(update={"status": "proposed"})
    if prop.fix is not None:
        fix = _part_at(body.get("fix"), as_of)
        if not decided:
            fix = fix.model_copy(update={"status": "proposed", "done_by": None, "done_at": None})
        elif prop.status == "rejected":
            fix = fix.model_copy(update={"status": "rejected"})
        prop.fix = fix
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
    "get",
    "list_",
    "list_checks",
    "next_check_id",
    "next_proposal_id",
    "save",
    "view",
]
