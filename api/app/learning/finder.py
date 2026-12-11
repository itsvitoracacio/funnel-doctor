"""The segment method each tick (SPEC 12 steps 3 and 4).

    recheck   plain code over every `suspected` watch item: dismiss it when an input after its start date was not bad,
              promote it when it holds PROMOTE_MIN or more free bad inputs
    scan      plain code, every allowed column value: the earliest date from which all its inputs are bad
    models    proposer, refine, rater: only when the scan shows a line nobody has judged, at most once per tick and target
    register  a rated segment goes on the watchlist; nothing alerts

Two targets use the same code: `sales` (inputs sales never worked) and `step` (inputs that failed a system step with no
rule explaining them). Nothing here knows the dataset's causes.
"""

from __future__ import annotations

import collections
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime

from psycopg.types.json import Jsonb

from app.constants import OVERLAP_DROP, PROMOTE_MIN, WATCH_CONFIDENCE, WATCH_MIN
from app.learning import columns as cols
from app.learning import segments as seg
from app.learning import watch
from app.learning.models import Models
from app.schemas import WatchSegment

log = logging.getLogger(__name__)


@dataclass
class Promotion:
    watch_id: str
    target: str
    segment: WatchSegment
    where: str
    rationale: str
    item_ids: list[str]  # the bad inputs of the segment no incident holds yet, oldest first


@dataclass
class Tick:
    promoted: list[Promotion] = field(default_factory=list)
    dismissed: list[str] = field(default_factory=list)
    registered: list[str] = field(default_factory=list)
    model_runs: int = 0


def _sel(rows: list[dict], target: seg.Target, test) -> list[dict]:
    return [r for r in rows if target.base(r) and test(r)]


def _since(sel: list[dict], start_at: datetime) -> list[dict]:
    return [r for r in sel if r["ts"] >= start_at]


def _segment(where: str, target: str, m: seg.Measure, node: seg.Node) -> WatchSegment:
    return WatchSegment(
        conditions=seg.conditions_of(node),
        support=m.bad_after,
        total=m.n_after,
        purity=round(m.bad_after / m.n_after, 4),
        starts_at=m.start_at,
        chance_matches=0,
        where_text=seg.text_of(node),
    )


# ---------------------------------------------------------------- recheck
def recheck(conn, rows: list[dict], as_of: datetime, eligible: set[str]) -> Tick:
    out = Tick()
    for it in conn.execute("SELECT * FROM watch_items WHERE status = 'suspected' ORDER BY id").fetchall():
        target = seg.TARGETS[it["target"]]
        test = seg.compile_where(it["where_clause"], set(cols.columns_for(it["target"])))
        start_at = datetime.fromisoformat(it["segment"]["starts_at"])
        after = _since(_sel(rows, target, test), start_at)
        good = [r for r in after if not target.bad(r)]
        if good:
            first = good[0]
            what = "was worked by sales" if it["target"] == "sales" else "did not fail a system step"
            conn.execute(
                """UPDATE watch_items SET status = 'dismissed', dismissed_at = %s, dismissed_reason = %s,
                       disproved_by_item_id = %s, last_checked_at = %s WHERE id = %s""",
                (
                    as_of,
                    f"An input of the segment dated {first['ts']:%Y-%m-%d} {what}.",
                    first["item_id"],
                    as_of,
                    it["id"],
                ),
            )
            out.dismissed.append(it["id"])
            continue
        bad = [r for r in after if target.bad(r)]
        free = [r for r in bad if r["item_id"] in eligible]
        conn.execute(
            "UPDATE watch_items SET n_after = %s, unworked_after = %s, last_checked_at = %s WHERE id = %s",
            (len(after), len(bad), as_of, it["id"]),
        )
        if len(free) >= PROMOTE_MIN or any(r.get("priority") == "P1" for r in free):
            segment = WatchSegment.model_validate(
                {**it["segment"], "support": len(bad), "total": len(after), "purity": 1.0}
            )
            out.promoted.append(
                Promotion(
                    it["id"],
                    it["target"],
                    segment,
                    it["where_clause"],
                    it["rationale"],
                    [r["item_id"] for r in free],
                )
            )
    return out


# ---------------------------------------------------------------- scan, propose, register
def _ids(sel: list[dict], target: seg.Target, start_at: datetime) -> set[str]:
    return {r["item_id"] for r in _since(sel, start_at)}


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(1, min(len(a), len(b)))


def _line_key(ln: dict) -> str:
    """A scan line is judged again only when it has doubled in size since the last time (5-9, 10-19, 20-39 inputs ...)."""
    size = int(math.log2(max(1, ln["measure"].n_after // WATCH_MIN)))
    return f"{ln['clause']}|{ln['measure'].start}|{size}"


def _listed(conn, rows, target_name: str) -> list[set[str]]:
    """Item-id sets of the target's suspected and promoted watch items, on today's data."""
    target = seg.TARGETS[target_name]
    allowed = set(cols.columns_for(target_name))
    out = []
    for it in conn.execute(
        "SELECT where_clause, segment FROM watch_items WHERE target = %s AND status <> 'dismissed'",
        (target_name,),
    ).fetchall():
        sel = _sel(rows, target, seg.compile_where(it["where_clause"], allowed))
        out.append(_ids(sel, target, datetime.fromisoformat(it["segment"]["starts_at"])))
    return out


def _diff(wk: list[dict], bad: list[dict], columns: list[str]) -> str:
    lines = []
    for c in columns:
        cw = collections.Counter(r.get(c) for r in wk)
        cu = collections.Counter(r.get(c) for r in bad)
        for v, n in cw.items():
            pw, pu = n / len(wk), cu.get(v, 0) / len(bad)
            if pw >= 0.5 and pu <= 0.2:
                lines.append((pw - pu, f"{c} = {v!r}: {pw:.0%} / {pu:.0%}"))
    lines.sort(key=lambda x: (-x[0], x[1]))
    return "\n".join(t for _, t in lines[:6])


def _test(where: str, target_name: str, rows: list[dict], origin: str) -> dict | None:
    target = seg.TARGETS[target_name]
    try:
        node = seg.parse(where, set(cols.columns_for(target_name)))
    except seg.SegmentError:
        return None
    test = lambda r: seg.matches(node, r)  # noqa: E731
    sel = _sel(rows, target, test)
    m = seg.best_start(sel, target)
    if m is None:
        return {"where": where, "node": node, "measure": None, "sel": sel, "origin": origin}
    return {
        "where": where,
        "node": node,
        "measure": m,
        "sel": sel,
        "origin": origin,
        "ids": _ids(sel, target, m.start_at),
    }


def _find(conn, rows, as_of, target_name: str, models: Models, lines: list[dict]) -> list[dict]:
    """Proposer, backtest, refine, overlap drop, rater. Returns the segments rated at WATCH_CONFIDENCE or more."""
    target = seg.TARGETS[target_name]
    columns = cols.columns_for(target_name)
    tested: list[dict] = []
    seen: set[str] = set()

    def add(where: str, origin: str) -> dict | None:
        k = seg.clause_key(where)
        if k in seen:
            return None
        seen.add(k)
        t = _test(where, target_name, rows, origin)
        if t is not None:
            tested.append(t)
        return t

    why: dict[str, str] = {}
    for p in models.propose(target_name, seg.scan_text(lines)):
        add(p["where"], "proposed")
        why[seg.clause_key(p["where"])] = str(p.get("why", ""))
    for t in list(tested):  # a segment with no pure stretch of its own goes once to refine
        if t["measure"] is not None:
            continue
        near = seg.best_start(t["sel"], target, purity=0.8)
        if near is None:
            continue
        after = _since(t["sel"], near.start_at)
        wk = [r for r in after if not target.bad(r)]
        bad = [r for r in after if target.bad(r)]
        diff = _diff(wk, bad, columns) if wk and bad else ""
        if not diff:
            continue
        revised = models.refine(target_name, near.start, len(wk), t["where"], diff)
        if revised and seg.clause_key(revised) != seg.clause_key(t["where"]):
            r2 = add(revised, "refined")
            if r2 is not None:
                why[seg.clause_key(revised)] = why.get(seg.clause_key(t["where"]), "")
    ok = [t for t in tested if t["measure"] is not None]
    ok.sort(
        key=lambda t: (
            -t["measure"].bad_after / t["measure"].n_after,
            _atoms(t["node"]),
            -t["measure"].bad_after,
            t["where"],
        )
    )
    kept: list[dict] = []
    for t in ok:  # a segment that mostly restates one already kept is dropped
        if any(_overlap(t["ids"], k["ids"]) >= OVERLAP_DROP for k in kept):
            continue
        kept.append(t)
    items = []
    for i, t in enumerate(kept):
        t["id"] = i
        m = t["measure"]
        earlier = set().union(*[k["ids"] for k in kept[:i]]) if i else set()
        items.append(
            {
                "id": i,
                "where": t["where"],
                "start": m.start,
                "n_after": m.n_after,
                "share_after": round(m.bad_after / m.n_after, 2),
                "share_before": m.share_before,
                "n_before": m.n_before,
                "share_already_in_earlier": round(len(t["ids"] & earlier) / max(1, len(t["ids"])), 2),
            }
        )
    ratings = models.rate(target_name, items)
    out = []
    for t in kept:
        conf, reason = ratings.get(t["id"], (0.0, ""))
        if conf >= WATCH_CONFIDENCE:
            t["confidence"] = conf
            t["rationale"] = " ".join(x for x in (why.get(seg.clause_key(t["where"]), ""), reason) if x)
            out.append(t)
    return out


def _atoms(n: seg.Node) -> int:
    return 1 if n.kind == "atom" else sum(_atoms(x) for x in n.items)


def _register(conn, as_of: datetime, target_name: str, t: dict, rows: list[dict]) -> str | None:
    key = seg.clause_key(t["where"])
    m: seg.Measure = t["measure"]
    if conn.execute(
        "SELECT 1 FROM watch_items WHERE target = %s AND segment_key = %s AND (start_date = %s OR status <> 'dismissed')",
        (target_name, key, m.start_at.date()),
    ).fetchone():
        return None  # on the list already (a dismissed segment may return, but only with a later start)
    segment = _segment(t["where"], target_name, m, t["node"])
    wid = watch.next_id(conn)
    conn.execute(
        """INSERT INTO watch_items (id, target, segment_key, segment, where_clause, start_date, n_after, unworked_after,
               share_before, confidence, rationale, status, first_seen_at, last_checked_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'suspected',%s,%s)""",
        (
            wid,
            target_name,
            key,
            Jsonb(segment.model_dump(mode="json")),
            t["where"],
            m.start_at.date(),
            m.n_after,
            m.bad_after,
            m.share_before,
            t["confidence"],
            t["rationale"],
            as_of,
            as_of,
        ),
    )
    return wid


def _scan_and_register(conn, rows, as_of, target_name: str, models: Models, out: Tick) -> None:
    target = seg.TARGETS[target_name]
    lines = seg.scan(rows, target, cols.columns_for(target_name))
    if not lines:
        return
    judged = {
        r["line_key"]
        for r in conn.execute("SELECT line_key FROM watch_seen WHERE target = %s", (target_name,))
    }
    listed = _listed(conn, rows, target_name)
    fresh = []
    for ln in lines:
        if _line_key(ln) in judged:
            continue
        ids = _ids(
            _sel(rows, target, lambda r, c=ln["column"], v=ln["value"]: r.get(c) == v),
            target,
            ln["measure"].start_at,
        )
        if any(_overlap(ids, s) >= OVERLAP_DROP for s in listed):
            continue  # already on the list
        fresh.append(ln)
    if not fresh:
        return
    out.model_runs += 1
    for t in _find(conn, rows, as_of, target_name, models, fresh):
        wid = _register(conn, as_of, target_name, t, rows)
        if wid:
            out.registered.append(wid)
    for ln in fresh:
        conn.execute(
            "INSERT INTO watch_seen (target, line_key, seen_at) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (target_name, _line_key(ln), as_of),
        )


def run(conn, rows: list[dict], as_of: datetime, models: Models, eligible: set[str]) -> Tick:
    """One tick of the method over the table `rows`. `eligible`: the unworked inputs that no incident and no active
    check holds yet; a segment is promoted on those."""
    out = recheck(conn, rows, as_of, eligible)
    for target_name in ("sales", "step"):
        _scan_and_register(conn, rows, as_of, target_name, models, out)
    if out.registered:  # a new item may already hold enough inputs
        again = recheck(conn, rows, as_of, eligible)
        out.promoted += [p for p in again.promoted if p.watch_id not in {q.watch_id for q in out.promoted}]
        out.dismissed += again.dismissed
    return out
