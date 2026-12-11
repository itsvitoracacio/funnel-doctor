"""Scope: which slice of the inputs is unworked, and only that slice? Deterministic, pure, no LLM (SPEC 12, step 2).

`build_feature_table` turns a pipeline `Snapshot` into one wide row per input. `search_cuts` looks for slices of one
condition, then of two conditions, whose unworked share is almost 1. It stops at the first level that has
survivors, removes the covered inputs and repeats for further causes. Shuffling the unworked labels tells how many
pure cuts chance alone produces at that size (`chance_matches`).

A cut is a set of inputs, so the search works on Python ints used as bitsets: one bit per input, in time order.
"""

from __future__ import annotations

import random
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from itertools import combinations
from typing import Any

from app.constants import FREEMAIL_DOMAINS
from app.schemas import Cut, CutCondition

MIN_SUPPORT = 15
PURITY = 0.95
MAX_CONDITIONS = 2
SHUFFLES = 20
MAX_VALUES = 60  # a column with more distinct values (ids, e-mail addresses) is not a slice, it is a key
MAX_ROUNDS = 10
ALTERNATIVES = 5
SEED = 12

# Columns that identify or label a row; never conditions of a cut.
# Columns that say whether a link or a record exists (an account, a territory change, an inactive or former owner),
# as opposed to columns that hold a value of it (status, tier, segment). On a tie the structural one explains better.
STRUCTURAL = {
    "has_account",
    "account_has_territory_change",
    "owner_inactive_at_assignment",
    "owner_is_old_ad",
}

META = {"item_id", "ts", "outcome", "judged", "unworked", "unexplained"}


@dataclass
class ScopedCut:
    cut: Cut
    item_ids: list[str]  # unexplained inputs inside the cut
    alternatives: list[Cut] = field(default_factory=list)  # other survivors of the same round, best first


@dataclass
class CutResult:
    cuts: list[ScopedCut]  # pure cuts, in the order they were found
    best_partial: Cut | None  # best cut of the last round when nothing survived; None when fully scoped
    unexplained: int
    covered: int  # unexplained inputs inside the pure cuts

    @property
    def scoped(self) -> bool:
        return bool(self.cuts)

    @property
    def unscoped(self) -> bool:
        """True when some unexplained inputs are left with no pure cut for them."""
        return self.covered < self.unexplained and self.best_partial is not None


# ------------------------------------------------------------------ feature table
def _band_hour(ts: datetime) -> str:
    h = ts.hour
    return "night" if h < 6 else "morning" if h < 12 else "afternoon" if h < 18 else "evening"


def _s(v: Any) -> str:
    if v is None:
        return "none"
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def build_feature_table(snapshot, explained: set[str] | None = None) -> list[dict]:
    """One row per input visible at `snapshot.as_of`, sorted by time.

    Columns come from the entities the snapshot joins: the form submission or list import, its contact and account,
    the MQL, routing row, notification row and the territory and team tables. Dates are bucketed (week, weekday, hour
    band). `explained` holds the item ids that an active check or an early step already explains; the label column
    `unexplained` is `unworked` minus those. `judged` is False for inputs whose window is still open; the search
    leaves them out.
    """
    # Imported here: pipeline.trace reads the same snapshot and must stay free of this package.
    from app.pipeline.trace import health_outcome, trace_all

    explained = explained or set()
    traces = trace_all(snapshot)
    rows: list[dict] = []
    for item in snapshot.items:
        t = traces[item.item_id]
        _, outcome = health_outcome({s.step: s.status for s in t.steps})
        m = item.mql
        r = snapshot.routing.get(m.mql_id) if m else None
        n = snapshot.notifications.get(m.mql_id) if m else None
        domain = (item.email or "").rsplit("@", 1)[-1].lower() if item.email else None
        owner_end = snapshot.team_end.get(r.assigned_to) if r else None
        owner_inactive = bool(r and owner_end is not None and owner_end <= r.assigned_at.date())
        old_ad = bool(
            r
            and any(
                c.old_ad == r.assigned_to and c.effective <= (m.ts.date())
                for c in snapshot.changes.get(item.account_id or "", [])
            )
        )
        unworked = outcome == "unworked"
        rows.append(
            {
                "item_id": item.item_id,
                "ts": item.ts,
                "outcome": outcome,
                "judged": outcome
                != "within_window",  # an input whose window is still open is not a verdict yet
                "unworked": unworked,
                "unexplained": unworked and item.item_id not in explained,
                # the input
                "item_type": item.item_type,
                "form_id": item.form_id,
                "priority": item.priority,
                "weekday": item.ts.strftime("%a"),
                "week": item.ts.strftime("%G-W%V"),
                "hour_band": _band_hour(item.ts),
                # contact and account
                "fit_tier": item.fit_tier,
                "customer_status": item.customer_status,
                "has_account": item.account_id is not None,
                "free_email": domain in FREEMAIL_DOMAINS if domain else None,
                "account_has_territory_change": bool(snapshot.changes.get(item.account_id or "")),
                # the MQL and what happened to it
                "mql_source": m.source if m else None,
                "assigned_to": r.assigned_to if r else None,
                "assigned_by": r.assigned_by if r else None,
                "routing_reason": r.reason if r else None,
                "owner_inactive_at_assignment": owner_inactive if r else None,
                "owner_is_old_ad": old_ad if r else None,
                "notification_channel": n.channel if n else None,
                "notification_delivered": n.delivered if n else None,
                "notification_error": n.error if n else None,
            }
        )
    rows.sort(key=lambda x: (x["ts"], x["item_id"]))
    return rows


def cut_item_ids(rows: list[dict], cut: Cut) -> set[str]:
    """Every input in `rows` that falls inside the cut (its conditions, from its first unworked input on)."""
    want = {(c.dimension, c.value) for c in cut.conditions}
    return {
        r["item_id"]
        for r in rows
        if (cut.starts_at is None or r["ts"] >= cut.starts_at) and all(_s(r.get(d)) == v for d, v in want)
    }


# ------------------------------------------------------------------ search
@dataclass(frozen=True)
class _Cond:
    dimension: str
    value: str


def _masks(rows: list[dict], dims: list[str]) -> dict[_Cond, int]:
    out: dict[_Cond, int] = defaultdict(int)
    for i, row in enumerate(rows):
        for d in dims:
            out[_Cond(d, _s(row.get(d)))] |= 1 << i
    return out


def _dims(rows: list[dict]) -> list[str]:
    seen: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for k, v in row.items():
            if k not in META:
                seen[k].add(_s(v))
    return sorted(k for k, vals in seen.items() if 2 <= len(vals) <= MAX_VALUES)


def _measure(mask: int, label: int) -> tuple[int, int, int] | None:
    """(start_index, support, total) of the cut, counted from its first unexplained input; None if it has none."""
    hit = mask & label
    if not hit:
        return None
    start = (hit & -hit).bit_length() - 1
    return start, hit.bit_count(), (mask >> start).bit_count()


def _candidates(
    masks: dict[_Cond, int], label: int, min_support: int, level: int
) -> list[tuple[tuple[_Cond, ...], int]]:
    """All cuts of `level` conditions (1 or 2) with enough unexplained inputs, as (conditions, mask)."""
    strong = {c: m for c, m in masks.items() if (m & label).bit_count() >= min_support}
    if level == 1:
        return [((c,), m) for c, m in strong.items()]
    out = []
    for (c1, m1), (c2, m2) in combinations(
        sorted(strong.items(), key=lambda kv: (kv[0].dimension, kv[0].value)), 2
    ):
        if c1.dimension == c2.dimension:
            continue
        m = m1 & m2
        if (
            m != m1 and m != m2 and (m & label).bit_count() >= min_support
        ):  # a pair equal to one side adds nothing
            out.append(((c1, c2), m))
    return out


def _pure(cands: list[tuple[tuple[_Cond, ...], int]], label: int, purity: float, min_support: int):
    found = []
    for conds, mask in cands:
        meas = _measure(mask, label)
        if meas is None:
            continue
        start, support, total = meas
        if support >= min_support and support / total >= purity:
            found.append((conds, mask, start, support, total))
    return found


def _chance(
    masks: dict[_Cond, int], n: int, k: int, level: int, min_support: int, purity: float, shuffles: int
) -> int:
    """Median number of pure cuts of `level` conditions when the k unexplained labels land on random inputs."""
    rng = random.Random(SEED + level)
    counts = []
    for _ in range(shuffles):
        label = 0
        for i in rng.sample(range(n), k):
            label |= 1 << i
        counts.append(len(_pure(_candidates(masks, label, min_support, level), label, purity, min_support)))
    return int(statistics.median(counts)) if counts else 0


def _to_cut(
    conds: tuple[_Cond, ...], start: int, support: int, total: int, rows: list[dict], chance: int
) -> Cut:
    return Cut(
        conditions=[CutCondition(dimension=c.dimension, value=c.value) for c in conds],
        support=support,
        total=total,
        purity=round(support / total, 4),
        starts_at=rows[start]["ts"],
        chance_matches=chance,
    )


def _rank(item: tuple) -> tuple:
    conds, _mask, _start, support, total = item
    # cleanest first, then widest: a cut with every input unworked beats a bigger one that is 96% unworked.
    # Same purity and same support: the cut on a structural feature wins, then the one with fewer conditions.
    structural = sum(c.dimension in STRUCTURAL for c in conds) / len(conds)
    return (
        -round(support / total, 2),
        -support,
        -structural,
        len(conds),
        [(c.dimension, c.value) for c in conds],
    )


def search_cuts(
    rows: list[dict],
    min_support: int = MIN_SUPPORT,
    purity: float = PURITY,
    max_conditions: int = MAX_CONDITIONS,
    shuffles: int = SHUFFLES,
) -> CutResult:
    """Find the slices that hold the unexplained inputs and little else. Rows come from `build_feature_table`."""
    rows = sorted((r for r in rows if r.get("judged", True)), key=lambda r: (r["ts"], r["item_id"]))
    unexplained_total = sum(1 for r in rows if r.get("unexplained"))
    active = list(range(len(rows)))  # indexes into rows still in play
    scoped: list[ScopedCut] = []
    covered = 0
    best_partial: Cut | None = None

    for _round in range(MAX_ROUNDS):
        sub = [rows[i] for i in active]
        label = 0
        for j, r in enumerate(sub):
            if r.get("unexplained"):
                label |= 1 << j
        k = label.bit_count()
        if k < min_support:
            break
        dims = _dims(sub)
        masks = _masks(sub, dims)

        survivors: list[tuple] = []
        level_found = 0
        partial_pool: list[tuple] = []
        for level in range(1, max_conditions + 1):
            cands = _candidates(masks, label, min_support, level)
            survivors = _pure(cands, label, purity, min_support)
            if survivors:
                level_found = level
                break
            for conds, mask in cands:
                meas = _measure(mask, label)
                if meas:
                    partial_pool.append((conds, mask, *meas))

        if not survivors:
            if partial_pool:
                best = max(
                    partial_pool, key=lambda x: (x[3] / x[4]) * (x[3] / k)
                )  # purity * share of unexplained
                conds, _m, start, support, total = best
                best_partial = _to_cut(conds, start, support, total, sub, 0)
            break

        survivors.sort(key=_rank)
        chance = _chance(masks, len(sub), k, level_found, min_support, purity, shuffles)
        conds, mask, start, support, total = survivors[0]
        alts = [
            _to_cut(c, s, sup, tot, sub, chance) for c, _m, s, sup, tot in survivors[1 : 1 + ALTERNATIVES]
        ]
        scoped.append(
            ScopedCut(
                cut=_to_cut(conds, start, support, total, sub, chance),
                item_ids=[
                    sub[j]["item_id"]
                    for j in range(len(sub))
                    if (mask >> j) & 1 and sub[j].get("unexplained")
                ],
                alternatives=alts,
            )
        )
        covered += support
        active = [active[j] for j in range(len(sub)) if not (mask >> j) & 1]

    return CutResult(cuts=scoped, best_partial=best_partial, unexplained=unexplained_total, covered=covered)
