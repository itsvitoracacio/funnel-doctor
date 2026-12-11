"""The learning loop of one tick (SPEC 12) and the decisions people take on it.

  discover   the segment method (app/learning/finder.py) keeps the watchlist; a promoted segment goes to S3's
             investigator for a proposal, which is stored with an incident
  approve    the prevention check goes live at the approval time; the fix waits for a person
  confirm    a person says the fix is done: the incident resolves and a 30 day monitoring window starts
  monitor    every day of that window, count the inputs the live check flags; a new flag opens a prevention_breach

Nothing here knows the three causes of the dataset: they live in app/constants.py and in the oracle test.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from psycopg.types.json import Jsonb

from app.engine.rules import value_for
from app.engine.severity import severity_for, sla_for
from app.learning import store
from app.learning.catalog import TEMPLATES, run_check
from app.pipeline.source import GRACE, Snapshot
from app.pipeline.trace import health_outcome, trace_all
from app.schemas import Diagnosis, Hypothesis, Proposal, ProposalPart

log = logging.getLogger(__name__)

MIN_SUPPORT = 15
UNSCOPED_SURGE = 40  # unexplained unworked inputs in 7 days, with no pure cut, before a person is paged
SURGE_WINDOW = timedelta(days=7)


class LoopError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class Opened:
    incident_id: str
    priority: str
    diag: Diagnosis


def _event(conn, incident_id: str, at: datetime, kind: str, detail: dict) -> None:
    conn.execute(
        "INSERT INTO incident_events (incident_id, at, kind, detail) VALUES (%s, %s, %s, %s)",
        (incident_id, at, kind, Jsonb(detail)),
    )


def _next_incident_id(conn) -> str:
    n = conn.execute(
        "SELECT COALESCE(max(substring(incident_id from '^INC-([0-9]+)$')::int), 0) AS n FROM incidents"
    ).fetchone()["n"]
    return f"INC-{n + 1:03d}"


# ---------------------------------------------------------------- notice
def _unworked(snap: Snapshot) -> dict[str, datetime]:
    """item_id -> the moment it became unworked (window end, or when the MQL should have appeared)."""
    out = {}
    for iid, t in trace_all(snap).items():
        steps = {s.step: s.status for s in t.steps}
        if health_outcome(steps)[1] == "unworked":
            out[iid] = min(t.window_end or (t.item.ts + GRACE), snap.as_of)
    return out


def _held(conn) -> set[str]:
    """Inputs already carried by the incident of a proposal."""
    return {
        r["item_id"]
        for r in conn.execute(
            """SELECT f.item_id FROM incident_findings f
               JOIN proposals p ON p.incident_id = f.incident_id"""
        )
    }


def _explained(snap: Snapshot) -> set[str]:
    out: set[str] = set()
    for c in snap.checks:
        out |= set(snap.check_hits(c))
    return out


# ---------------------------------------------------------------- discover
def _scope_text(prop: Proposal) -> str:
    if prop.scope and prop.scope.conditions:
        return ", ".join(f"{c.dimension} = {c.value}" for c in prop.scope.conditions)
    return "unscoped"


def _diagnosis_for(prop: Proposal, title: str) -> Diagnosis:
    supported = next((h for h in prop.hypotheses if h.verdict == "supported"), None) or (
        prop.hypotheses[0] if prop.hypotheses else None
    )
    return Diagnosis(
        reason=title,
        root_cause=supported.statement if supported else "No cause is confirmed yet; open the proposal.",
        probable_solution=(
            prop.fix.description if prop.fix else "A person takes over: no check could be scoped."
        ),
        confidence=None,
        source="llm" if prop.trace_url else "template",
        trace_url=prop.trace_url,
    )


def _save_diagnosis(conn, incident_id: str, d: Diagnosis) -> None:
    conn.execute(
        """INSERT INTO diagnoses (incident_id, context_hash, reason, root_cause, probable_solution, confidence,
                                  source, model, trace_url)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (
            incident_id,
            "proposal",
            d.reason,
            d.root_cause,
            d.probable_solution,
            d.confidence,
            d.source,
            d.model,
            d.trace_url,
        ),
    )


def _open_incident(
    conn,
    snap: Snapshot,
    as_of: datetime,
    *,
    cause_id: str,
    entity_key: str,
    step: str,
    title: str,
    items: list[str],
    kind: str = "incident",
    check_id: str | None = None,
    first_found: dict[str, datetime],
) -> tuple[str, str]:
    """Insert the incident and its findings. Returns (incident_id, priority)."""
    traces = trace_all(snap)
    value = sum(value_for(traces[i]) for i in items)
    p1 = any(snap.by_id[i].priority == "P1" for i in items)
    sev = severity_for(value, p1)
    sla = sla_for(sev)
    iid = _next_incident_id(conn)
    conn.execute(
        """INSERT INTO incidents (incident_id, cause_id, entity_key, step, title, severity, opened_at,
                                  sla_ack_hours, sla_resolve_hours, kind, check_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            iid,
            cause_id,
            entity_key,
            step,
            title,
            sev,
            as_of,
            sla.ack_hours,
            sla.resolve_hours,
            kind,
            check_id,
        ),
    )
    insert_findings(conn, iid, items, traces, first_found, as_of, snap)
    _event(
        conn,
        iid,
        as_of,
        "detected",
        {
            "rule": "learning" if kind == "incident" else "check",
            "affected_count": len(items),
            "value_at_stake_usd": value,
            "severity": sev,
            **({"check_id": check_id} if check_id else {}),
        },
    )
    return iid, "P1" if p1 else "P2"


def insert_findings(conn, iid, items, traces, first_found, as_of, snap) -> None:
    rows = []
    for i in items:
        t = traces[i]
        found = min(first_found.get(i, as_of), as_of)
        rows.append((iid, i, t.item.item_type, found, value_for(t)))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO incident_findings (incident_id, item_id, item_type, found_at, value_usd) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            rows,
        )


def _investigate(
    conn, snap: Snapshot, as_of: datetime, explained: set[str], eligible: set[str] | None = None
):
    """One tick of the segment method (SPEC 12 steps 2 to 4), then the agent's draft for each promoted segment.

    Returns a result with `.cuts` (one entry per promoted watch item: `.cut`, `.item_ids`, `.watch_id`, `.where_text`)
    and a function that drafts the proposals. Isolated so tests can replace it."""
    from types import SimpleNamespace

    from app.agent.investigator import investigate
    from app.learning import finder, table
    from app.learning.cuts import ScopedCut, build_feature_table
    from app.learning.models import models_for
    from app.schemas import Cut

    rows = table.load(conn, snap)
    eligible = (
        set(eligible)
        if eligible is not None
        else {r["item_id"] for r in rows if r["outcome"] == "unworked"} - set(explained)
    )
    tick = finder.run(conn, rows, as_of, models_for(conn), eligible=eligible)
    cuts = []
    for p in tick.promoted:
        cut = Cut(**p.segment.model_dump(exclude={"where_text"}))
        cuts.append(
            SimpleNamespace(
                cut=cut,
                item_ids=p.item_ids,
                watch_id=p.watch_id,
                where_text=p.segment.where_text,
                rationale=p.rationale,
                scoped=ScopedCut(cut, p.item_ids, []),
            )
        )
    result = SimpleNamespace(cuts=cuts, best_partial=None, unexplained=0, covered=0)

    def draft() -> list[Proposal]:
        if not cuts:
            return []
        feature_rows = build_feature_table(snap, explained=set(explained))
        by_cut = SimpleNamespace(cuts=[c.scoped for c in cuts], best_partial=None, unexplained=0, covered=0)
        found = {
            _cut_key(d.scope): d for d in investigate(conn, snap, by_cut, as_of, rows=feature_rows) if d.scope
        }
        # A promoted segment always opens an incident: without a catalog check it carries its scope and the
        # proposer's rationale, and a person takes it over.
        return [found.get(_cut_key(c.cut)) or _segment_draft(c, as_of) for c in cuts]

    return result, draft


def _segment_draft(c, as_of: datetime) -> Proposal:
    n = len(c.item_ids)
    return Proposal(
        proposal_id="",
        created_at=as_of,
        scoped=True,
        scope=c.cut,
        hypotheses=[Hypothesis(statement=c.rationale or c.where_text, verdict="inconclusive", evidence=[])]
        if (c.rationale or c.where_text)
        else [],
        fix=ProposalPart(
            description="Sales leadership decides whether to work this segment, then confirms.",
            owner="external",
            status="proposed",
            request_text=(
                f"{n} inputs where {c.where_text} have gone unworked since {c.cut.starts_at:%Y-%m-%d}. "
                "Is skipping them intended? If not, please assign owners and work them."
            ),
            affected_rows=n,
        ),
        status="proposed",
    )


def _cut_key(scope) -> str:
    return "&".join(sorted(f"{c.dimension}={c.value}" for c in scope.conditions)) if scope else ""


def discover(conn, snap: Snapshot, as_of: datetime, *, auto_approve: bool = False) -> list[Opened]:
    unworked = _unworked(snap)
    explained = _explained(snap) | _held(conn)
    cand = {i: t for i, t in unworked.items() if i not in explained}
    try:
        result, draft_fn = _investigate(conn, snap, as_of, explained)
    except ImportError:
        log.warning(
            "learning loop: the segment method or the investigator is not available; nothing discovered"
        )
        return []
    if not getattr(result, "cuts", None):
        return []
    out: list[Opened] = []
    try:
        drafts = draft_fn()
    except Exception:  # the loop never stops detection
        log.exception("investigation failed at %s", as_of)
        return []
    cuts = {_cut_key(c.cut): c for c in getattr(result, "cuts", [])}
    for draft in drafts:
        c = cuts.get(_cut_key(draft.scope))
        try:
            with conn.transaction():
                opened = _store_proposal(
                    conn,
                    snap,
                    as_of,
                    draft,
                    cand,
                    list(c.item_ids) if c else None,
                    getattr(c, "where_text", None),
                )
                if c is not None and getattr(c, "watch_id", None):
                    iid = opened[1].incident_id if opened else _incident_of_check(conn, draft.check)
                    _mark_promoted(conn, c.watch_id, as_of, iid)
                if (
                    opened is not None
                ):  # an input belongs to one incident: later segments of this tick skip it
                    for r in conn.execute(
                        "SELECT item_id FROM incident_findings WHERE incident_id = %s",
                        (opened[1].incident_id,),
                    ):
                        cand.pop(r["item_id"], None)
        except Exception:
            log.exception("storing a proposal failed at %s", as_of)
            continue
        if opened is None:
            continue
        prop, o = opened
        if auto_approve and prop.check is not None:
            approve(conn, prop.proposal_id, "auto", as_of)
        out.append(o)
    return out


def _incident_of_check(conn, check) -> str | None:
    """The incident of the proposal that already carries the same check, for a segment promoted onto it."""
    if check is None:
        return None
    r = conn.execute(
        """SELECT p.incident_id FROM checks c JOIN proposals p ON p.proposal_id = c.proposal_id
           WHERE c.template = %s AND c.params = %s ORDER BY c.check_id LIMIT 1""",
        (check.template, Jsonb(check.params)),
    ).fetchone()
    return r["incident_id"] if r else None


def _mark_promoted(conn, watch_id: str, as_of: datetime, incident_id: str | None) -> None:
    conn.execute(
        "UPDATE watch_items SET status = 'promoted', promoted_at = %s, promoted_incident_id = %s WHERE id = %s",
        (as_of, incident_id, watch_id),
    )


def _store_proposal(
    conn,
    snap,
    as_of,
    draft: Proposal,
    cand: dict[str, datetime],
    cut_ids: list[str] | None = None,
    scope_text: str | None = None,
):
    check = draft.check
    if check is not None:
        if check.template not in TEMPLATES:
            log.warning("proposal names unknown template %s; treated as unscoped", check.template)
            check = None
        else:
            hits = run_check(snap, check.template, check.params)
            items = sorted(i for i in (cut_ids or hits) if i in cand)
    if check is None:
        items = sorted(i for i in (cut_ids if cut_ids is not None else cand) if i in cand)
    elif conn.execute(
        "SELECT 1 FROM checks WHERE template = %s AND params = %s", (check.template, Jsonb(check.params))
    ).fetchone():
        return None  # the same check was already proposed; its incident keeps collecting inputs
    if not items:
        return None
    prop = draft.model_copy(deep=True)
    prop.proposal_id = store.next_proposal_id(conn)
    prop.created_at = as_of
    prop.status = "proposed"
    prop.check = (
        check.model_copy(
            update={"check_id": store.next_check_id(conn), "status": "proposed", "active_from": None}
        )
        if check
        else None
    )
    if prop.check:
        prop.check.proposal_id = prop.proposal_id
    prop.scoped = bool(draft.scoped and (check is not None or (draft.scope and draft.scope.conditions)))
    for part in (prop.prevention, prop.fix):
        if part is not None:
            part.status, part.done_by, part.done_at = "proposed", None, None
    if prop.fix is not None and prop.fix.affected_rows is None:
        prop.fix.affected_rows = len(items)
    scope = scope_text or _scope_text(prop)
    title = (
        f"{len(items)} unworked inputs share {scope}"
        if prop.scoped
        else f"{len(items)} unworked inputs, no common cause found"
    )
    step = TEMPLATES[check.template].step if check else "status_updated"
    iid, priority = _open_incident(
        conn,
        snap,
        as_of,
        cause_id=check.template if check else "unscoped",
        entity_key=scope,
        step=step,
        title=title,
        items=items,
        first_found=cand,
    )
    prop.incident_id = iid
    store.save(conn, prop)
    _event(
        conn,
        iid,
        as_of,
        "proposal",
        {
            "proposal_id": prop.proposal_id,
            "scoped": prop.scoped,
            "check_id": prop.check.check_id if prop.check else None,
        },
    )
    diag = _diagnosis_for(prop, title)
    _save_diagnosis(conn, iid, diag)
    _event(
        conn,
        iid,
        as_of,
        "diagnosed",
        {"source": diag.source, "model": diag.model, "confidence": diag.confidence},
    )
    return prop, Opened(iid, priority, diag)


# ---------------------------------------------------------------- decisions
def _row(conn, proposal_id: str) -> dict:
    r = conn.execute("SELECT * FROM proposals WHERE proposal_id = %s FOR UPDATE", (proposal_id,)).fetchone()
    if r is None:
        raise LoopError(404, "proposal not found")
    return r


def _parts(part: str | None) -> tuple[str, ...]:
    if part is None:
        return store.PARTS
    if part not in store.PARTS:
        raise LoopError(422, f"unknown part {part!r}")
    return (part,)


def _decide(conn, r: dict, parts: tuple[str, ...], verdict: str, who: str, at: datetime, reason: str | None):
    """Record the verdict on each named part (all must still be waiting) and refresh the row columns."""
    body = r["body"]
    ds = body.setdefault("decisions", {})
    if len(parts) == 1 and not body.get(parts[0]):
        raise LoopError(409, f"this proposal has no {parts[0]} part")
    taken = store.decisions(r)
    for p in [q for q in parts if body.get(q)] or store.part_names(body):
        if p in taken:
            raise LoopError(409, f"the {p} is already {taken[p]['verdict']}")
        ds[p] = {"verdict": verdict, "at": at.isoformat(), "by": who, "reason": reason}
        if p == "proposal":
            continue
        if verdict == "rejected":
            body[p]["status"] = "rejected"
        elif p == "prevention":
            body[p].update(status="applied", done_by=who, done_at=at.isoformat())
        else:
            body[p]["status"] = "awaiting_confirmation"
    row = {**r, "body": body}
    store.update_body(conn, r["proposal_id"], body, **store.settle(row))


def approve(conn, proposal_id: str, actor: str, at: datetime, part: str | None = None) -> Proposal:
    r = _row(conn, proposal_id)
    parts = _parts(part)
    body = r["body"]
    if not body.get("check"):
        raise LoopError(409, "this proposal has no check to approve: a person takes over the incident")
    at = max(at, r["created_at"])
    who = (actor or "").strip() or "unknown"
    _decide(conn, r, parts, "approved", who, at, None)
    iid = r["incident_id"]
    if "prevention" in parts and body.get("prevention"):
        cid = body["check"]["check_id"]
        conn.execute("UPDATE checks SET status = 'active', active_from = %s WHERE check_id = %s", (at, cid))
        body["check"]["status"], body["check"]["active_from"] = "active", at.isoformat()
        store.update_body(conn, proposal_id, body)
        _event(
            conn, iid, at, "prevention_applied", {"actor": who, "check_id": cid, "proposal_id": proposal_id}
        )
    if "fix" in parts and body.get("fix"):
        _event(conn, iid, at, "updated", {"proposal_id": proposal_id, "fix_approved_by": who})
    conn.execute(
        "UPDATE incidents SET acknowledged_at = %s, acknowledged_by = %s "
        "WHERE incident_id = %s AND acknowledged_at IS NULL AND resolved_at IS NULL",
        (at, who, iid),
    )
    if conn.execute(
        "SELECT 1 FROM incidents WHERE incident_id = %s AND acknowledged_by = %s AND acknowledged_at = %s",
        (iid, who, at),
    ).fetchone():
        _event(conn, iid, at, "acknowledged", {"actor": who, "via": "approve"})
    return store.get(conn, proposal_id, at)


def reject(
    conn, proposal_id: str, actor: str, reason: str | None, at: datetime, part: str | None = None
) -> Proposal:
    r = _row(conn, proposal_id)
    parts = _parts(part)
    if not (reason or "").strip():
        raise LoopError(422, "a reason is required to reject a proposal")
    at = max(at, r["created_at"])
    who = (actor or "").strip() or "unknown"
    if all(p in store.decisions(r) for p in store.part_names(r["body"])):
        raise LoopError(409, f"proposal is already {r['status']}")
    _decide(conn, r, parts, "rejected", who, at, reason.strip())
    body = r["body"]
    if "prevention" in parts and body.get("check"):
        conn.execute("UPDATE checks SET status = 'retired' WHERE check_id = %s", (body["check"]["check_id"],))
    _event(
        conn,
        r["incident_id"],
        at,
        "updated",
        {"proposal_id": proposal_id, "rejected_by": who, "reason": reason.strip(), "part": part or "both"},
    )
    return store.get(conn, proposal_id, at)


def confirm(conn, proposal_id: str, actor: str, part: str, at: datetime) -> Proposal:
    r = _row(conn, proposal_id)
    body = r["body"]
    if part != "fix":
        raise LoopError(
            409, "the prevention part is applied by the system on approve; only the fix is confirmed"
        )
    fix_d = store.decisions(r).get("fix")
    if (
        not body.get("fix")
        or fix_d is None
        or fix_d["verdict"] != "approved"
        or body["fix"]["status"] != "awaiting_confirmation"
    ):
        raise LoopError(409, "the fix is not awaiting confirmation")
    iid = r["incident_id"]
    inc = conn.execute("SELECT * FROM incidents WHERE incident_id = %s FOR UPDATE", (iid,)).fetchone()
    at = max(at, fix_d["at"], inc["opened_at"])
    who = (actor or "").strip() or "unknown"
    body["fix"].update(status="confirmed", done_by=who, done_at=at.isoformat())
    store.update_body(conn, proposal_id, body)
    until = at + timedelta(days=store.MONITORING_DAYS)
    conn.execute(
        "UPDATE incidents SET resolved_at = %s, resolved_by = %s, resolution_kind = 'manual', monitoring_until = %s "
        "WHERE incident_id = %s AND resolved_at IS NULL",
        (at, who, until, iid),
    )
    _event(conn, iid, at, "fix_confirmed", {"actor": who, "proposal_id": proposal_id})
    _event(conn, iid, at, "resolved", {"kind": "manual", "actor": who, "monitoring_until": until.isoformat()})
    return store.get(conn, proposal_id, at)


# ---------------------------------------------------------------- after approval
def follow(conn, snap: Snapshot, as_of: datetime) -> list[Opened]:
    """Once per tick: new flags on a live check either join the open incident of its proposal (fix not confirmed
    yet) or, during the monitoring window, are counted and open a prevention_breach."""
    out: list[Opened] = []
    traces = trace_all(snap)
    unworked = _unworked(snap)
    live = {c.check_id: c for c in snap.checks}
    rows = conn.execute(
        """SELECT p.proposal_id, p.status AS pstatus, p.body->'check' AS pcheck, i.*
           FROM proposals p JOIN incidents i ON i.incident_id = p.incident_id
           WHERE p.status IN ('proposed', 'approved') AND p.body->'check' <> 'null'::jsonb
           ORDER BY i.incident_id"""
    ).fetchall()
    for inc in rows:
        c = live.get(inc["pcheck"]["check_id"])
        if c is not None:
            hits = snap.check_hits(c)
        elif inc["pstatus"] == "proposed":  # the proposal waits: its check is not live, but it still counts
            hits = run_check(snap, inc["pcheck"]["template"], inc["pcheck"]["params"])
        else:
            continue
        if inc["resolved_at"] is None:  # fix not confirmed yet: new unworked flags join the incident
            attached = {
                r["item_id"]
                for r in conn.execute(
                    "SELECT item_id FROM incident_findings WHERE incident_id = %s", (inc["incident_id"],)
                )
            }
            new = sorted(i for i in hits if i in unworked and i not in attached)
            if new:
                insert_findings(conn, inc["incident_id"], new, traces, unworked, as_of, snap)
                _bump(conn, inc, snap, as_of, len(new))
            continue
        until = inc["monitoring_until"]
        if c is None or until is None or not (inc["resolved_at"] <= as_of < until):
            continue
        new_flags = sorted(i for i in hits if snap.by_id[i].ts > inc["resolved_at"])
        day = as_of.date().isoformat()
        if not conn.execute(
            "SELECT 1 FROM incident_events WHERE incident_id = %s AND kind = 'monitoring_day' AND detail->>'date' = %s",
            (inc["incident_id"], day),
        ).fetchone():
            n = conn.execute(
                "SELECT count(*) n FROM incident_events WHERE incident_id = %s AND kind = 'monitoring_day'",
                (inc["incident_id"],),
            ).fetchone()["n"]
            _event(
                conn,
                inc["incident_id"],
                as_of,
                "monitoring_day",
                {"date": day, "day": n + 1, "new_flags": len(new_flags)},
            )
        if new_flags:
            out += _breach(conn, snap, as_of, c, new_flags, inc)
    return out


def _bump(conn, inc: dict, snap: Snapshot, as_of: datetime, added: int) -> None:
    """Findings were added to an open incident: refresh its totals, escalate severity (never down), log it."""
    from app.engine.severity import escalate

    rows = conn.execute(
        "SELECT item_id, value_usd FROM incident_findings WHERE incident_id = %s", (inc["incident_id"],)
    ).fetchall()
    value = float(sum(r["value_usd"] for r in rows))
    p1 = any(r["item_id"] in snap.by_id and snap.by_id[r["item_id"]].priority == "P1" for r in rows)
    sev = escalate(inc["severity"], severity_for(value, p1))
    detail: dict = {"added": added, "affected_count": len(rows), "value_at_stake_usd": value}
    if sev != inc["severity"]:
        sla = sla_for(sev)
        conn.execute(
            "UPDATE incidents SET severity = %s, sla_ack_hours = %s, sla_resolve_hours = %s WHERE incident_id = %s",
            (sev, sla.ack_hours, sla.resolve_hours, inc["incident_id"]),
        )
        detail["severity"] = {"from": inc["severity"], "to": sev}
    _event(conn, inc["incident_id"], as_of, "updated", detail)


def _breach(conn, snap, as_of, c, new_flags: list[str], origin: dict) -> list[Opened]:
    traces = trace_all(snap)
    open_breach = conn.execute(
        "SELECT * FROM incidents WHERE kind = 'prevention_breach' AND check_id = %s AND resolved_at IS NULL "
        "ORDER BY incident_id LIMIT 1",
        (c.check_id,),
    ).fetchone()
    first_found = {i: snap.by_id[i].ts for i in new_flags}
    if open_breach:
        attached = {
            r["item_id"]
            for r in conn.execute(
                "SELECT item_id FROM incident_findings WHERE incident_id = %s", (open_breach["incident_id"],)
            )
        }
        new = [i for i in new_flags if i not in attached]
        if new:
            insert_findings(conn, open_breach["incident_id"], new, traces, first_found, as_of, snap)
            _bump(conn, open_breach, snap, as_of, len(new))
        return []
    already = {
        r["item_id"]
        for r in conn.execute(
            "SELECT f.item_id FROM incident_findings f JOIN incidents i USING (incident_id) WHERE i.kind = 'prevention_breach' AND i.check_id = %s",
            (c.check_id,),
        )
    }
    new = [i for i in new_flags if i not in already]
    if not new:
        return []
    title = f"{c.name}: the check fired again after the fix"
    iid, priority = _open_incident(
        conn,
        snap,
        as_of,
        cause_id="prevention_breach",
        entity_key=c.check_id,
        step=c.step,
        title=title,
        items=new,
        kind="prevention_breach",
        check_id=c.check_id,
        first_found=first_found,
    )
    prop = store.get(conn, origin["proposal_id"], as_of)
    diag = Diagnosis(
        reason=title,
        root_cause="The fix was confirmed, and the live check flagged new inputs of the same kind.",
        probable_solution=prop.fix.description
        if prop and prop.fix
        else "Reopen the fix with the owning team.",
        source="template",
    )
    _save_diagnosis(conn, iid, diag)
    _event(
        conn,
        iid,
        as_of,
        "prevention_breach",
        {
            "check_id": c.check_id,
            "proposal_id": origin["proposal_id"],
            "origin_incident": origin["incident_id"],
        },
    )
    _event(conn, iid, as_of, "diagnosed", {"source": diag.source})
    return [Opened(iid, priority, diag)]
