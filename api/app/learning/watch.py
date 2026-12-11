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


def revert_after(conn: psycopg.Connection, cutoff: datetime) -> int:
    """Rewind support. Puts every watch item that was dismissed or promoted after `cutoff` back to `suspected` and
    sets `last_checked_at` back to `cutoff`. Items first seen after `cutoff` and `watch_seen` rows are deleted by
    the rewind itself (`RESET_AND_REWIND_EXTRA`); call this after that delete. Returns how many items it reverted."""
    n = conn.execute(
        """UPDATE watch_items SET status = 'suspected', dismissed_at = NULL, dismissed_reason = NULL,
               disproved_by_item_id = NULL, promoted_at = NULL, promoted_incident_id = NULL
           WHERE dismissed_at > %s OR promoted_at > %s""",
        (cutoff, cutoff),
    ).rowcount
    conn.execute(
        "UPDATE watch_items SET last_checked_at = %s WHERE last_checked_at > %s",
        (cutoff, cutoff),
    )
    return n
