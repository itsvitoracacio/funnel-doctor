"""Replay of the learning loop over the past, and its grade against the known patterns (SPEC 12, "Grading").

`replay` runs the real daily tick (`engine.runner.run_tick`) in learning mode with auto-approve over a range of days,
inside the caller's transaction. `grade` then reads what the loop left behind: the watch items with the day each one
reached the watchlist and the day it was promoted, and compares their segments with the patterns the data holds.

The patterns appear here only as truth to grade against, never in what the loop detects:
- three sales patterns (inputs sales does not work): the newsletter form from 2026-06-30, the low-tier pattern from
  2026-07-01 (tier D or not set, priority not P1, any form but the newsletter), and customers, never worked;
- the three engineering causes of `ORACLE_CAUSE_COUNTS`, found on the step target.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.constants import ORACLE_CAUSE_COUNTS
from app.learning import columns as cols
from app.learning import segments as seg
from app.learning import table
from app.pipeline.source import load_snapshot
from app.pipeline.trace import trace_all

MATCH_RECALL = 0.8  # the matching segments together hold this share of the pattern's inputs seen so far
BELONGS_PRECISION = 0.5  # a segment belongs to a pattern when this share of its inputs are the pattern's
DATE_TARGET_DAYS = 7  # the start date a segment gets should be this close to the true one

NEWSLETTER_START = date(2026, 6, 30)
TIER_START = date(2026, 7, 1)


def _eod(d: datetime) -> datetime:
    return d.astimezone(UTC).replace(hour=23, minute=59, second=59, microsecond=0)


def replay(conn, start: datetime, end: datetime, *, step_days: int = 1) -> int:
    """Daily ticks from `start` to `end` with auto-approve. Returns the number of ticks. Empties the derived state first."""
    from app.engine import runner  # noqa: PLC0415

    conn.execute(
        "TRUNCATE incident_events, alert_deliveries, diagnoses, incident_findings, incidents, proposals, checks, "
        "watch_items, watch_seen RESTART IDENTITY CASCADE"
    )
    day, n = _eod(start), 0
    while day <= end:
        runner.run_tick(conn, day, deliver=False, commit=False, auto_approve=True)
        day += timedelta(days=step_days)
        n += 1
    return n


@dataclass
class Truth:
    name: str
    target: str  # 'sales' or 'step'
    true_start: date
    items: set[str]


@dataclass
class PatternGrade:
    name: str
    items: int
    on_watchlist: date | None = None
    promoted: date | None = None
    date_error_days: int | None = None
    watch_ids: list[str] = field(default_factory=list)

    @property
    def date_ok(self) -> bool:
        return self.date_error_days is not None and self.date_error_days <= DATE_TARGET_DAYS


@dataclass
class Grade:
    patterns: list[PatternGrade]
    watch_items: int
    extras: list[dict]  # watch items that match no known pattern

    def as_dict(self) -> dict[str, Any]:
        return {
            "patterns": {
                p.name: {
                    "items": p.items,
                    "on_watchlist": p.on_watchlist.isoformat() if p.on_watchlist else None,
                    "promoted": p.promoted.isoformat() if p.promoted else None,
                    "date_error_days": p.date_error_days,
                    "watch_items": p.watch_ids,
                }
                for p in self.patterns
            },
            "watch_items": self.watch_items,
            "extra_watch_items": len(self.extras),
        }


def truths(rows: list[dict], seeded) -> list[Truth]:
    """The known patterns as sets of input ids, from the table and the pipeline's own cause assignment."""
    sales = [r for r in rows if seg.SALES.base(r) and seg.SALES.bad(r)]

    def tier(r):
        return r["fit_tier"] in (None, "D") and r["priority"] != "P1" and r["form_id"] != "frm_newsletter"

    news = {
        r["item_id"] for r in sales if r["form_id"] == "frm_newsletter" and r["ts"].date() >= NEWSLETTER_START
    }
    low = {r["item_id"] for r in sales if tier(r) and r["ts"].date() >= TIER_START}
    cust = {r["item_id"] for r in sales if r["customer_status"] == "Customer"}
    by_ts = {r["item_id"]: r["ts"].date() for r in rows}
    out = [
        Truth("newsletter", "sales", NEWSLETTER_START, news),
        Truth("tier", "sales", TIER_START, low),
        Truth("customers", "sales", min((by_ts[i] for i in cust), default=NEWSLETTER_START), cust),
    ]
    traces = trace_all(seeded)  # the pipeline's own cause assignment, not the loop's view
    for cid in ORACLE_CAUSE_COUNTS:
        items = {i for i, t in traces.items() if t.cause_id == cid}
        out.append(
            Truth(f"cause {cid}", "step", min((by_ts[i] for i in items), default=NEWSLETTER_START), items)
        )
    return out


def _ids(it: dict, rows: list[dict]) -> set[str]:
    target = seg.TARGETS[it["target"]]
    test = seg.compile_where(it["where_clause"], set(cols.columns_for(it["target"])))
    start_at = datetime.fromisoformat(it["segment"]["starts_at"])
    return {r["item_id"] for r in rows if target.base(r) and test(r) and r["ts"] >= start_at}


def grade(conn, as_of: datetime) -> Grade:
    snap = load_snapshot(conn, as_of)
    rows = table.load(conn, snap)
    seen_ts = {r["item_id"]: r["ts"] for r in rows}
    items = conn.execute("SELECT * FROM watch_items ORDER BY first_seen_at, id").fetchall()
    ids = {it["id"]: _ids(it, rows) for it in items}
    known = truths(rows, replace(load_snapshot(conn, as_of), mode="seeded"))
    pats: list[PatternGrade] = []
    for t in known:
        g = PatternGrade(t.name, len(t.items))
        mine = [it for it in items if it["target"] == t.target and ids[it["id"]]]
        belong = [it for it in mine if len(ids[it["id"]] & t.items) / len(ids[it["id"]]) >= BELONGS_PRECISION]
        g.watch_ids = [it["id"] for it in belong]

        def first_day(stamp: str, belong=belong, t=t) -> tuple[date | None, list[dict]]:
            covered: set[str] = set()
            used: list[dict] = []
            for it in sorted((x for x in belong if x[stamp] is not None), key=lambda x: (x[stamp], x["id"])):
                covered |= ids[it["id"]]
                used.append(it)
                seen = {i for i in t.items if seen_ts[i] <= it[stamp]}
                if seen and len(covered & seen) / len(seen) >= MATCH_RECALL:
                    return it[stamp].date(), list(used)
            return None, []

        g.on_watchlist, used = first_day("first_seen_at")
        g.promoted, _ = first_day("promoted_at")
        if used:
            g.date_error_days = min(abs((it["start_date"] - t.true_start).days) for it in used)
        pats.append(g)
    extras = [
        {
            "id": it["id"],
            "where": it["where_clause"],
            "status": it["status"],
            "first_seen": it["first_seen_at"].date(),
        }
        for it in items
        if ids[it["id"]]
        and not any(
            it["target"] == t.target
            and len(ids[it["id"]] & t.items) / len(ids[it["id"]]) >= BELONGS_PRECISION
            for t in known
        )
    ]
    return Grade(pats, len(items), extras)
