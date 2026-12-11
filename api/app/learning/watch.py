"""The watchlist (SPEC 12 step 4): storage and the time-travel read side.

A watch item is visible from `first_seen_at`. Its status, as of a virtual moment, is `dismissed` or `promoted` only
once that decision was taken, so scrubbing the clock back shows it as `suspected` again.
"""

from __future__ import annotations

from datetime import datetime

import psycopg

from app.schemas import WatchItem, WatchSegment


def next_id(conn: psycopg.Connection) -> str:
    n = conn.execute(
        "SELECT COALESCE(max(substring(id from '^WCH-([0-9]+)$')::int), 0) AS n FROM watch_items"
    ).fetchone()["n"]
    return f"WCH-{n + 1:03d}"


def to_item(r: dict, as_of: datetime) -> WatchItem:
    dismissed = r["dismissed_at"] is not None and r["dismissed_at"] <= as_of
    promoted = not dismissed and r["promoted_at"] is not None and r["promoted_at"] <= as_of
    return WatchItem(
        id=r["id"],
        segment=WatchSegment.model_validate(r["segment"]),
        start_date=r["start_date"],
        n_after=r["n_after"],
        unworked_after=r["unworked_after"],
        share_before=r["share_before"],
        confidence=r["confidence"],
        rationale=r["rationale"],
        status="dismissed" if dismissed else "promoted" if promoted else "suspected",
        first_seen_at=r["first_seen_at"],
        last_checked_at=min(r["last_checked_at"], as_of),
        dismissed_at=r["dismissed_at"] if dismissed else None,
        dismissed_reason=r["dismissed_reason"] if dismissed else None,
        disproved_by_item_id=r["disproved_by_item_id"] if dismissed else None,
        promoted_incident_id=r["promoted_incident_id"] if promoted else None,
    )


def list_(conn: psycopg.Connection, as_of: datetime, status: str | None = None) -> list[WatchItem]:
    rows = conn.execute(
        "SELECT * FROM watch_items WHERE first_seen_at <= %s ORDER BY first_seen_at, id", (as_of,)
    ).fetchall()
    items = [to_item(r, as_of) for r in rows]
    return [i for i in items if status is None or i.status == status]
