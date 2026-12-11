"""Simulation clock: read and write `sim_state`, advance the frontier one daily tick at a time, reset.

Time travel is a read filter; advancing is the only thing that writes. `advance` runs
`app.engine.runner.run_tick(conn, tick_time, deliver=...)` once per tick between the frontier and `to`. Each tick
is its own transaction together with the frontier update, so a crashed tick leaves the frontier at the last good one.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from app.config import get_settings
from app.engine import runner
from app.learning import store as learning_store
from app.schemas import SimState

# Derived tables written by the engine. `heartbeats` is system health (S5), not simulation output: reset keeps it.
DERIVED_TABLES = (
    "incident_events",
    "alert_deliveries",
    "diagnoses",
    "incident_findings",
    "incidents",
    "proposals",
    "checks",
)


# Derived tables with their own virtual-time column that rewind trims, besides the ones it handles by hand (incidents,
# proposals, checks). A table that does not exist yet is skipped. S3's watchlist tables go here once they exist;
# `test_rewind_knows_every_derived_table` fails until they do.
RESET_AND_REWIND_EXTRA: tuple[tuple[str, str], ...] = (
    ("watch_items", "first_seen_at"),
    ("watch_seen", "seen_at"),
)


class RewindError(Exception):
    """A rewind that is refused. `status` is the HTTP status the router answers with."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


@dataclass
class AdvanceCounts:
    ticks_run: int = 0
    incidents_opened: int = 0
    incidents_resolved: int = 0
    alerts_sent: int = 0


def _utc(ts: datetime) -> datetime:
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)


def get_state(conn: psycopg.Connection) -> SimState:
    """`get_state(conn) -> SimState`. The single sim_state row."""
    r = conn.execute(
        "SELECT sim_start, sim_end, frontier, tick_seconds FROM sim_state WHERE id = 1"
    ).fetchone()
    return SimState(**r, detection_mode=get_settings().detection_mode)


def resolve_as_of(conn: psycopg.Connection, as_of: datetime | None) -> datetime:
    """`resolve_as_of(conn, as_of) -> datetime`. The `as_of` every read endpoint uses: the given one (naive = UTC) or the frontier."""
    return get_state(conn).frontier if as_of is None else _utc(as_of)


def day_end(ts: datetime) -> datetime:
    """`day_end(ts) -> datetime`. 23:59:59 UTC of the day containing `ts`: the moment a daily check "sees" that whole day."""
    return ts.astimezone(UTC).replace(hour=23, minute=59, second=59, microsecond=0)


def advance(
    conn: psycopg.Connection, to: datetime, deliver: bool = True, auto_approve: bool = False
) -> tuple[SimState, AdvanceCounts]:
    """`advance(conn, to, deliver=True) -> (SimState, AdvanceCounts)`.

    One tick per day D, stamped D 23:59:59 UTC (the check of day D runs at the end of D), for every such moment after
    the frontier and at or before `to` (clamped to sim_end). The frontier lands on the last tick run, so after any
    advance it is a 23:59:59 moment (or sim_start on a fresh clock). A `to` before the next day-end runs nothing:
    going back in time is a read filter (`as_of`), not a write. Calling it twice with the same `to` is a no-op the
    second time. Concurrent callers serialize on the sim_state row lock.
    """
    to = _utc(to)
    counts = AdvanceCounts()
    while True:
        conn.commit()  # fresh transaction; the row lock below is held until this tick commits
        st = conn.execute(
            "SELECT frontier, sim_end, tick_seconds FROM sim_state WHERE id = 1 FOR UPDATE"
        ).fetchone()
        tick_at = day_end(st["frontier"])
        if tick_at <= st["frontier"]:
            tick_at += timedelta(days=1)
        if tick_at > min(to, st["sim_end"]):
            conn.commit()
            break
        try:
            extra = {"auto_approve": True} if auto_approve else {}
            res = runner.run_tick(conn, tick_at, deliver=deliver, **extra)
            conn.execute("UPDATE sim_state SET frontier = %s, updated_at = now() WHERE id = 1", (tick_at,))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        counts.ticks_run += 1
        counts.incidents_opened += getattr(res, "incidents_opened", 0)
        counts.incidents_resolved += getattr(res, "incidents_resolved", 0)
        counts.alerts_sent += getattr(res, "alerts_sent", 0)
    return get_state(conn), counts


def reset(conn: psycopg.Connection) -> SimState:
    """`reset(conn) -> SimState`. Empties the derived tables (incidents, findings, events, diagnoses, deliveries)
    and returns the frontier to sim_start. Source tables and heartbeats are untouched."""
    conn.commit()
    conn.execute("SELECT frontier FROM sim_state WHERE id = 1 FOR UPDATE")
    extra = [
        t
        for t, _ in RESET_AND_REWIND_EXTRA
        if conn.execute("SELECT to_regclass(%s) AS t", (t,)).fetchone()["t"]
    ]
    conn.execute(f"TRUNCATE {', '.join((*DERIVED_TABLES, *extra))} RESTART IDENTITY CASCADE")
    conn.execute("UPDATE sim_state SET frontier = sim_start, updated_at = now() WHERE id = 1")
    conn.commit()
    return get_state(conn)


def _revert_incidents(conn: psycopg.Connection, cutoff: datetime) -> None:
    """Incidents that survive a rewind go back to what they were at the cutoff: an acknowledgement or resolution after
    it is undone, and a title, member list, severity or SLA the engine changed after it is put back from the
    revision log (migration 006)."""
    conn.execute(
        """UPDATE incidents SET acknowledged_at = NULL, acknowledged_by = NULL
           WHERE opened_at <= %s AND acknowledged_at > %s""",
        (cutoff, cutoff),
    )
    conn.execute(
        """UPDATE incidents SET resolved_at = NULL, resolved_by = NULL, resolution_kind = NULL, monitoring_until = NULL
           WHERE opened_at <= %s AND resolved_at > %s""",
        (cutoff, cutoff),
    )
    first = conn.execute(
        """SELECT DISTINCT ON (r.incident_id) r.incident_id, r.before
           FROM incident_revisions r JOIN incidents i USING (incident_id)
           WHERE i.opened_at <= %s AND r.recorded_after >= %s
           ORDER BY r.incident_id, r.revision_id""",
        (cutoff, cutoff),
    ).fetchall()
    for r in first:
        b = r["before"]
        conn.execute(
            """UPDATE incidents SET entity_key = %s, title = %s, severity = %s, sla_ack_hours = %s, sla_resolve_hours = %s
               WHERE incident_id = %s""",
            (
                b["entity_key"],
                b["title"],
                b["severity"],
                b["sla_ack_hours"],
                b["sla_resolve_hours"],
                r["incident_id"],
            ),
        )
    conn.execute("DELETE FROM incident_revisions WHERE recorded_after >= %s", (cutoff,))


def _revert_proposals(conn: psycopg.Connection, cutoff: datetime) -> None:
    """Proposals made before the cutoff keep only the decisions taken up to it, and their checks follow: a check
    approved after the cutoff is `proposed` again, one retired by a later rejection is `proposed` again."""
    for r in conn.execute("SELECT * FROM proposals WHERE created_at <= %s", (cutoff,)).fetchall():
        body = r["body"]
        ds = learning_store.decisions(r)
        kept = {p: d for p, d in ds.items() if d["at"] <= cutoff}
        if len(kept) == len(ds):
            continue
        raw = body.get("decisions") or {}
        if kept:
            body["decisions"] = {p: raw[p] for p in kept if p in raw}
        else:
            body.pop("decisions", None)  # a proposal nobody has decided carries no decisions key
        for part in ("prevention", "fix"):
            if body.get(part):
                shown = learning_store._part_at(body[part], kept.get(part), cutoff)
                body[part] = shown.model_dump(mode="json")
        chk = body.get("check")
        if chk:
            verdict = (kept.get("prevention") or {}).get("verdict")
            status = {"approved": "active", "rejected": "retired"}.get(verdict, "proposed")
            keep_from = status == "active"
            conn.execute(
                "UPDATE checks SET status = %s, active_from = CASE WHEN %s THEN active_from END WHERE check_id = %s",
                (status, keep_from, chk["check_id"]),
            )
            chk["status"] = status
            if not keep_from:
                chk["active_from"] = None
        row = {**r, "body": body, "decided_at": None}  # the row columns are rebuilt from the kept decisions
        learning_store.update_body(conn, r["proposal_id"], body, **learning_store.settle(row))


def rewind(conn: psycopg.Connection, to: datetime) -> SimState:
    """`rewind(conn, to) -> SimState`. Moves the frontier back to the end of day `to` and erases everything derived
    after that moment, in one transaction.

    Erased: incidents opened after it (with their findings, timeline, diagnoses and deliveries), findings written by
    a later tick, events and deliveries stamped after it, proposals and checks made after it, rows of the extra
    derived tables. Kept but reverted: incidents acknowledged or resolved after it reopen, title, members, severity
    and SLA go back, proposals decided after it are undecided again. Source tables and heartbeats are untouched. Raises RewindError when `to` is
    before sim_start (422) or its day ends at or after the frontier (409).
    """
    cutoff = day_end(_utc(to))
    conn.commit()
    try:
        st = conn.execute("SELECT frontier, sim_start FROM sim_state WHERE id = 1 FOR UPDATE").fetchone()
        if cutoff < st["sim_start"]:
            raise RewindError(
                f"{cutoff.date()} is before the start of the replay ({st['sim_start'].date()})", 422
            )
        if cutoff >= st["frontier"]:
            raise RewindError(
                f"rewind goes back: the end of {cutoff.date()} is not before the frontier ({st['frontier'].isoformat()})",
                409,
            )
        _revert_incidents(conn, cutoff)
        _revert_proposals(conn, cutoff)
        gone = [
            r["incident_id"]
            for r in conn.execute(
                "SELECT incident_id FROM incidents WHERE opened_at > %s", (cutoff,)
            ).fetchall()
        ]
        conn.execute("DELETE FROM proposals WHERE created_at > %s OR incident_id = ANY(%s)", (cutoff, gone))
        conn.execute(
            "DELETE FROM checks WHERE created_at > %s OR proposal_id NOT IN (SELECT proposal_id FROM proposals) "
            "AND proposal_id IS NOT NULL",
            (cutoff,),
        )
        conn.execute(
            "DELETE FROM incidents WHERE opened_at > %s", (cutoff,)
        )  # cascades findings, events, ...
        conn.execute(  # written by a later tick, or (rows from before migration 006) observable only later
            "DELETE FROM incident_findings WHERE COALESCE(recorded_after >= %s, found_at > %s)",
            (cutoff, cutoff),
        )
        conn.execute("DELETE FROM incident_events WHERE at > %s", (cutoff,))
        conn.execute("DELETE FROM alert_deliveries WHERE virtual_at > %s", (cutoff,))
        for table, col in RESET_AND_REWIND_EXTRA:
            if conn.execute("SELECT to_regclass(%s) AS t", (table,)).fetchone()["t"]:
                conn.execute(f"DELETE FROM {table} WHERE {col} > %s", (cutoff,))
        from app.learning import watch  # S3's: watch items decided after the day are suspected again

        if conn.execute("SELECT to_regclass('watch_items') AS t").fetchone()["t"]:
            watch.revert_after(conn, cutoff)
        conn.execute("UPDATE sim_state SET frontier = %s, updated_at = now() WHERE id = 1", (cutoff,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get_state(conn)
