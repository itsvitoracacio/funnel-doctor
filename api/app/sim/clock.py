"""Simulation clock: read and write `sim_state`, advance the frontier one daily tick at a time, reset.

Time travel is a read filter; advancing is the only thing that writes. `advance` runs
`app.engine.runner.run_tick(conn, tick_time, deliver=...)` once per tick between the frontier and `to`. Each tick
is its own transaction together with the frontier update, so a crashed tick leaves the frontier at the last good one.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from app.engine import runner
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
    return SimState(**r)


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
    conn.execute(f"TRUNCATE {', '.join(DERIVED_TABLES)} RESTART IDENTITY CASCADE")
    conn.execute("UPDATE sim_state SET frontier = sim_start, updated_at = now() WHERE id = 1")
    conn.commit()
    return get_state(conn)
