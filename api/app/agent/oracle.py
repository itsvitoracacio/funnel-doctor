"""Replay of the learning loop over the past, and its grade against the three known causes (SPEC 12, "Grading").

`replay` walks the days: load the snapshot of the day, drop what an active check or a failed baseline step already
explains, search cuts, investigate the cuts not seen before, and approve every proposal that carries a check (the
check then explains its inputs from that day on). `grade` compares what was proposed with the causes that
`ORACLE_CAUSE_COUNTS` counts. The known causes appear here only as ids to grade against, never in what is detected.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.agent.investigator import _catalog, _defaults, _evaluate, cut_key, investigate
from app.constants import ORACLE_CAUSE_COUNTS
from app.learning.cuts import CutResult, ScopedCut, build_feature_table, cut_item_ids, search_cuts
from app.pipeline.source import load_snapshot
from app.pipeline.trace import trace_all
from app.schemas import Proposal

# Failures of these steps explain an input from day one. `mql_created` is left out on purpose: the catalog has a
# "submission without MQL" template, so a missing MQL is something the loop must be able to learn about.
BASELINE_STEPS = ("capture",)
MAX_TRIES = 3  # a slice whose investigation failed is retried on the next ticks, this many times in all
MATCH_RECALL = 0.8  # a proposal finds a cause when its scope holds this share of the cause's items
BELONGS_PRECISION = 0.5  # a proposal belongs to a cause when this share of its scope is that cause's items


@dataclass
class Record:
    proposal: Proposal
    proposed_at: datetime
    scope_items: set[str]


@dataclass
class CauseGrade:
    cause_id: str
    items: int
    found: bool
    proposal_id: str | None = None
    template: str | None = None
    recall: float = 0.0
    precision: float = 0.0
    first_bad_item: datetime | None = None
    proposed_at: datetime | None = None
    days_after_first_bad: int | None = None


@dataclass
class Grade:
    causes: list[CauseGrade]
    proposals: int
    wrong: list[Record] = field(default_factory=list)  # belong to no known cause: reported, not scored

    def as_dict(self) -> dict[str, Any]:
        return {
            "causes": {
                c.cause_id: {
                    "found": c.found,
                    "items": c.items,
                    "recall": round(c.recall, 3),
                    "precision": round(c.precision, 3),
                    "template": c.template,
                    "days_after_first_bad_item": c.days_after_first_bad,
                }
                for c in self.causes
            },
            "proposals": self.proposals,
            "wrong_proposals": len(self.wrong),
        }


def _eod(d: datetime) -> datetime:
    return d.replace(hour=23, minute=59, second=59, microsecond=0)


def replay(
    conn,
    start: datetime,
    end: datetime,
    *,
    catalog: Any | None = None,
    step_days: int = 1,
    investigate_fn=investigate,
) -> list[Record]:
    """Daily learning-mode ticks from `start` to `end` with auto-approve. Returns every proposal made."""
    templates = _catalog(catalog)
    active: list[tuple[str, dict]] = []  # approved checks: (template_id, params)
    seen: set[str] = set()
    tries: dict[str, int] = {}
    out: list[Record] = []
    day = _eod(start.astimezone(UTC))
    n = 1
    while day <= end:
        snap = load_snapshot(conn, day)
        traces = trace_all(snap)
        explained = {
            i
            for i, t in traces.items()
            if any(s.status == "failed" and s.step in BASELINE_STEPS for s in t.steps)
        }
        for tid, params in active:
            t = templates[tid]
            explained |= set(_evaluate(t, snap, {**_defaults(t), **params}))
        rows = build_feature_table(snap, explained)
        res = search_cuts(rows)
        fresh = [s for s in res.cuts if cut_key(s.cut) not in seen]
        if fresh:
            seen.update(cut_key(s.cut) for s in fresh)
            by_cut = {cut_key(s.cut): s for s in fresh}
            proposals = investigate_fn(
                conn,
                snap,
                CutResult(fresh, None, res.unexplained, res.covered),
                day,
                rows=rows,
                catalog=catalog,
                first_number=n,
            )
            n += len(fresh)
            for p in proposals:
                key = cut_key(p.scope) if p.scope else ""
                s: ScopedCut | None = by_cut.get(key)
                if not p.scoped and tries.get(key, 0) < MAX_TRIES - 1:
                    tries[key] = (
                        tries.get(key, 0) + 1
                    )  # a model failure or timeout: look at this slice again next tick
                    seen.discard(key)
                    continue
                out.append(Record(p, day, set(s.item_ids) if s else set()))
                if p.check is not None:
                    active.append((p.check.template, dict(p.check.params)))
        day += timedelta(days=step_days)
    return out


def grade(records: list[Record], final_snapshot) -> Grade:
    """Compare the proposals with the known causes, using the pipeline's own item-to-cause assignment."""
    traces = trace_all(final_snapshot)
    table = build_feature_table(final_snapshot)
    by_cause: dict[str, set[str]] = {c: set() for c in ORACLE_CAUSE_COUNTS}
    for i, t in traces.items():
        if t.cause_id in by_cause:
            by_cause[t.cause_id].add(i)

    # A proposal's scope is its cut: the inputs matching its conditions from its start date, counted on the final data.
    scopes = {id(r): cut_item_ids(table, r.proposal.scope) if r.proposal.scope else set() for r in records}

    def overlap(rec: Record, items: set[str]) -> tuple[float, float]:
        scope = scopes[id(rec)]
        hit = len(scope & items)
        return (hit / len(items) if items else 0.0, hit / len(scope) if scope else 0.0)

    causes: list[CauseGrade] = []
    for cid, items in sorted(by_cause.items()):
        first = min((traces[i].item.ts for i in items), default=None)
        g = CauseGrade(cid, len(items), False, first_bad_item=first)
        scored = [(overlap(r, items), r) for r in records]
        matches = [x for x in scored if x[0][0] >= MATCH_RECALL]
        if matches:
            (recall, precision), r = min(matches, key=lambda x: (x[1].proposed_at, -x[0][1]))
            g.found = True
            g.proposal_id = r.proposal.proposal_id
            g.template = r.proposal.check.template if r.proposal.check else None
            g.recall, g.precision = recall, precision
            g.proposed_at = r.proposed_at
            g.days_after_first_bad = (r.proposed_at - first).days if first else None
        causes.append(g)
    wrong = [
        r for r in records if all(overlap(r, items)[1] < BELONGS_PRECISION for items in by_cause.values())
    ]
    return Grade(causes, len(records), wrong)
