"""Opportunities (SPEC 3, 12): inputs with sales activity inside the response window and no status change.

Not an incident and no alert. Plain code over the trace: the sales_activity step passed on an activity (not on a
status change) and the status_updated step failed, so the window is over and the status never moved. Grouped by
the Monday-start week of the MQL, the same week the weekly report uses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.data.windows import week_start
from app.pipeline.source import Snapshot
from app.pipeline.trace import ItemTrace, trace_all

SAMPLE = 5


@dataclass(frozen=True)
class WeekOpportunities:
    week_start: datetime
    count: int
    items: list[ItemTrace]  # up to SAMPLE, earliest first


def is_opportunity(t: ItemTrace) -> bool:
    if t.item.mql is None:
        return False
    sales, status = t.step("sales_activity"), t.step("status_updated")
    return sales.status == "ok" and sales.code == "ok_activity" and status.status == "failed"


def opportunities(snap: Snapshot, weeks: list[datetime]) -> list[WeekOpportunities]:
    by_week: dict[datetime, list[ItemTrace]] = {w: [] for w in weeks}
    for t in trace_all(snap).values():
        if is_opportunity(t):
            by_week.setdefault(week_start(t.item.mql.ts), []).append(t)
    out = []
    for w in sorted(by_week):
        ts = sorted(by_week[w], key=lambda t: (t.item.mql.ts, t.item.item_id))
        out.append(WeekOpportunities(w, len(ts), ts[:SAMPLE]))
    return out
