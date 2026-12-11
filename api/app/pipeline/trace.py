"""The six-step trace of one input, and its set-based form for the whole list.

`evaluate_item` decides (status, cause, timing); `describe_steps` turns that decision into the contract's
`StepResult`s with the reason and the lookups behind each step. Both read one `Snapshot`, so a list of 1,100 inputs
costs a handful of queries.

Step semantics (SPEC section 1):
  * pending  - the response window (or the grace period for a missing row) is still open at as_of; never a failure.
  * skipped  - the input does not exist (no MQL, so nothing to route, notify or work).
  * failed   - the first failed step defines the item's cause.
Hard failures (a form that created no MQL, an owner who left, an alert that bounced) are visible as soon as the row
exists. Window-gated failures (no sales activity, status not updated) exist only once the window has closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from app.constants import FREEMAIL_DOMAINS
from app.pipeline.source import GRACE, OUTAGE_LOOKBACK, Item, Snapshot
from app.pipeline.windows import window_end
from app.schemas import STEPS, CheckResult, EventSummary, Lookup, StepResult

LABELS = {
    "capture": "Capture",
    "mql_created": "MQL creation",
    "routed": "Routing",
    "notified": "Notification",
    "sales_activity": "Sales activity",
    "status_updated": "Status update",
}
SPECIFIC_CAUSES = ("1a", "2b", "3a")
HARD_STEPS = ("mql_created", "routed", "notified")  # fail as soon as the row (or its absence) is observable


@dataclass
class StepEval:
    step: str
    status: str  # ok | failed | pending | skipped
    code: str
    at: datetime | None = None  # when the step happened (ok)
    found_at: datetime | None = None  # when a failure became observable
    cause_id: str | None = None
    entity: str | None = None  # what is broken, for specific causes: form id, old AD, channel


@dataclass
class ItemTrace:
    item: Item
    steps: list[StepEval]
    window_end: datetime | None
    assigned_to: str | None
    verdict: str
    failed_step: str | None
    cause_id: str | None
    failed_checks: list[str] = field(default_factory=list)  # added checks that flag the input

    def step(self, name: str) -> StepEval:
        return next(s for s in self.steps if s.step == name)

    @property
    def failed(self) -> list[StepEval]:
        return [s for s in self.steps if s.status == "failed"]

    @property
    def failed_causes(self) -> set[str]:
        return {s.cause_id for s in self.failed if s.cause_id}


# ---------------------------------------------------------------- decision
def evaluate_item(snap: Snapshot, item: Item) -> ItemTrace:
    t = _evaluate_steps(snap, item)
    if snap.mode == "learning":
        t = _learning_view(snap, t)
    if snap.checks:
        t.failed_checks = [c.check_id for c in snap.checks if item.item_id in snap.check_hits(c)]
    return t


def _learning_view(snap: Snapshot, t: ItemTrace) -> ItemTrace:
    """Learning mode (SPEC 12): `routed` and `notified` stay skipped until a check for them is live, and no step
    names a cause: causes are discovered, not known."""
    live = snap.live_steps()
    steps = []
    for s in t.steps:
        if s.step in ("routed", "notified") and s.step not in live and s.status != "skipped":
            s = StepEval(s.step, "skipped", "no_check")
        elif s.cause_id and not s.cause_id.startswith("generic"):
            s = replace(s, cause_id=f"generic:{s.step}", entity=None)
        steps.append(s)
    return _finish(t.item, steps, t.window_end, t.assigned_to)


def _evaluate_steps(snap: Snapshot, item: Item) -> ItemTrace:
    A = snap.as_of
    m = item.mql
    wend = window_end(m.ts, m.priority) if m else None
    steps = [StepEval("capture", "ok", "ok", at=item.ts)]

    # 2. mql_created
    if m:
        steps.append(StepEval("mql_created", "ok", "ok", at=m.ts))
    elif A < item.ts + GRACE:
        steps.append(StepEval("mql_created", "pending", "grace"))
    elif snap.is_freemail_excluded(item):
        steps.append(StepEval("mql_created", "skipped", "freemail_stopped"))
    else:
        outage = item.item_id in snap.outage()
        steps.append(
            StepEval(
                "mql_created",
                "failed",
                "outage" if outage else "no_mql",
                found_at=item.ts + GRACE,
                cause_id="1a" if outage else "generic:mql_created",
                entity=item.form_id if outage else None,
            )
        )
    if m is None:
        steps += [StepEval(s, "skipped", "no_mql") for s in STEPS[2:]]
        return _finish(item, steps, None, None)

    # 3. routed
    r = snap.routing.get(m.mql_id)
    assigned_to = r.assigned_to if r else None
    if r is None:
        grace_over = A >= m.ts + GRACE
        steps.append(
            StepEval("routed", "failed", "no_row", found_at=m.ts + GRACE, cause_id="generic:routed")
            if grace_over
            else StepEval("routed", "pending", "grace")
        )
    else:
        mdate = m.ts.date()
        chg = next(
            (
                c
                for c in snap.changes.get(item.account_id or "", [])
                if c.effective <= mdate and c.old_ad == r.assigned_to
            ),
            None,
        )
        end = snap.team_end.get(r.assigned_to)
        if chg:
            steps.append(
                StepEval(
                    "routed", "failed", "territory", found_at=r.assigned_at, cause_id="2b", entity=chg.old_ad
                )
            )
        elif r.assigned_to == "SYS-QUEUE":
            steps.append(
                StepEval("routed", "failed", "sys_queue", found_at=r.assigned_at, cause_id="generic:routed")
            )
        elif end is not None and end <= mdate:
            steps.append(
                StepEval(
                    "routed", "failed", "owner_inactive", found_at=r.assigned_at, cause_id="generic:routed"
                )
            )
        else:
            steps.append(StepEval("routed", "ok", "ok", at=r.assigned_at))

    # 4. notified
    n = snap.notifications.get(m.mql_id)
    if n is not None:
        if n.delivered:
            steps.append(StepEval("notified", "ok", "ok", at=n.sent_at))
        else:
            steps.append(
                StepEval(
                    "notified", "failed", "undelivered", found_at=n.sent_at, cause_id="3a", entity=n.channel
                )
            )
    elif A < m.ts + GRACE:
        steps.append(StepEval("notified", "pending", "grace"))
    else:
        code = "no_row_import" if item.item_type == "list_import" else "no_row"
        steps.append(StepEval("notified", "failed", code, found_at=m.ts + GRACE, cause_id="generic:notified"))

    # 5 and 6 share the window
    w = snap.worked.get(m.mql_id)
    status_at = w.changed_at if w and w.changed_at <= wend else None
    acts = snap.activity_between(item.contact_id, m.ts, min(wend, A))
    act_at = acts[0].ts if acts else None
    if status_at or act_at:
        firsts = [t for t in (act_at, status_at) if t]
        first = min(firsts)
        steps.append(
            StepEval("sales_activity", "ok", "ok_activity" if first == act_at else "ok_status", at=first)
        )
    elif A < wend:
        steps.append(StepEval("sales_activity", "pending", "window_open"))
    else:
        steps.append(
            StepEval("sales_activity", "failed", "none", found_at=wend, cause_id="generic:sales_activity")
        )
    if status_at:
        steps.append(StepEval("status_updated", "ok", "ok", at=status_at))
    elif A < wend:
        steps.append(StepEval("status_updated", "pending", "window_open"))
    else:
        steps.append(
            StepEval(
                "status_updated",
                "failed",
                "late" if w else "none",
                found_at=wend,
                cause_id="generic:status_updated",
            )
        )
    return _finish(item, steps, wend, assigned_to)


def health_outcome(steps: dict[str, str]) -> tuple[str, str]:
    """(health, outcome) for the two table columns. Outcome is the status step; a skipped status means the input never became an MQL."""
    health = (
        "failed"
        if any(
            steps.get(k) == "failed"
            for k in ("capture", "mql_created", "routed", "notified", "sales_activity")
        )
        else "healthy"
    )
    outcome = {"ok": "worked", "pending": "within_window"}.get(steps.get("status_updated", ""), "unworked")
    if steps.get("mql_created") == "skipped":  # a free-mail submission expected not to become an MQL
        outcome = "excluded"
    return health, outcome


def _finish(item: Item, steps: list[StepEval], wend: datetime | None, assigned_to: str | None) -> ItemTrace:
    failed = [s for s in steps if s.status == "failed"]
    if failed:
        verdict, first = "failed", failed[0]
    elif any(s.status == "pending" for s in steps):
        verdict, first = "in_progress", None
    else:
        verdict, first = "healthy", None
    return ItemTrace(
        item,
        steps,
        wend,
        assigned_to,
        verdict,
        first.step if first else None,
        first.cause_id if first else None,
    )


def trace_all(snap: Snapshot) -> dict[str, ItemTrace]:
    """Set-based: one pass over every input visible at as_of. Memoised on the snapshot."""
    if snap._traces is None:
        snap._traces = {i.item_id: evaluate_item(snap, i) for i in snap.items}
    return snap._traces


# ---------------------------------------------------------------- summaries
def to_summary(
    t: ItemTrace, incident_id: str | None = None, incident_ids: list[str] | None = None
) -> EventSummary:
    i = t.item
    steps = {s.step: s.status for s in t.steps}
    health, outcome = health_outcome(steps)
    if t.failed_checks:
        health = "failed"
    return EventSummary(
        item_id=i.item_id,
        item_type=i.item_type,
        timestamp=i.ts,
        contact_id=i.contact_id,
        contact_email=i.email,
        account_id=i.account_id,
        account_name=i.account_name,
        form_id=i.form_id,
        form_name=i.form_name,
        mql_id=i.mql.mql_id if i.mql else None,
        assigned_to=t.assigned_to,
        priority=i.priority,
        window_end=t.window_end,
        steps=steps,
        verdict=t.verdict,
        health=health,
        outcome=outcome,
        failed_step=t.failed_step,
        cause_id=t.cause_id,
        failed_checks=t.failed_checks,
        incident_id=incident_id,
        incident_ids=incident_ids or [],
    )


# ---------------------------------------------------------------- explanation
def _iso(v: Any) -> Any:
    return v.isoformat() if hasattr(v, "isoformat") else v


def _lk(name: str, table: str, query: str, result: Any, note: str | None = None) -> Lookup:
    return Lookup(name=name, source_table=table, query=query, result=result, note=note)


def describe_steps(snap: Snapshot, t: ItemTrace) -> list[StepResult]:
    """The contract's StepResults: what was expected, what was observed, why, and the lookups behind it."""
    item, A = t.item, snap.as_of
    m = item.mql
    out: list[StepResult] = []
    for s in t.steps:
        expected, observed, reason, lookups = _describe(snap, t, s, item, m, A)
        out.append(
            StepResult(
                step=s.step,
                label=LABELS[s.step],
                status=s.status,
                at=s.at,
                expected=expected,
                observed=observed,
                reason=reason,
                cause_id=s.cause_id,
                lookups=lookups,
            )
        )
    return out


def check_results(snap: Snapshot, t: ItemTrace) -> list[CheckResult]:
    """Every live check on one input, old rows included: the check applies from its go-live time on all rows."""
    from app.learning.catalog import applicable

    out = []
    for c in snap.checks:
        hit = snap.check_hits(c).get(t.item.item_id)
        if hit:
            status, reason = "failed", hit.reason
        elif not applicable(snap, c.template, c.params, t.item):
            status, reason = "not_applicable", None
        else:
            status, reason = "ok", None
        out.append(
            CheckResult(
                check_id=c.check_id,
                name=c.name,
                status=status,
                active_from=c.active_from,
                reason=reason,
                lookups=[
                    _lk(
                        c.name,
                        "checks",
                        f"checks WHERE check_id = '{c.check_id}'",
                        [{"template": c.template, "params": c.params}],
                    )
                ],
            )
        )
    return out


def _describe(snap: Snapshot, t: ItemTrace, s: StepEval, item: Item, m, A: datetime):
    step, code = s.step, s.code
    lookups: list[Lookup] = []
    reason: str | None = None
    wend = t.window_end
    skipped = "No MQL exists for this input, so {} cannot be evaluated."
    if code == "no_check":
        return (
            f"{LABELS[step]} is evaluated once a check for it is live.",
            "Not evaluated.",
            "No check yet.",
            lookups,
        )

    if step == "capture":
        expected = "The submission or import is recorded."
        what = (
            f"Form submission {item.item_id} on {item.form_id}"
            if item.form_id
            else f"List import row {item.item_id}"
        )
        observed = f"{what} recorded at {item.ts:%Y-%m-%d %H:%M} UTC."
        table, q = (
            ("form_submissions", f"form_submissions WHERE submission_id = '{item.item_id}'")
            if item.form_id
            else ("mql_events", f"mql_events WHERE mql_id = '{item.item_id}'")
        )
        lookups.append(
            _lk(
                "Input recorded",
                table,
                q,
                [
                    {
                        "id": item.item_id,
                        "timestamp": _iso(item.ts),
                        "form_id": item.form_id,
                        "contact_id": item.contact_id,
                        "source": item.source,
                    }
                ],
            )
        )
        return expected, observed, None, lookups

    if step == "mql_created":
        expected = "A qualifying submission creates an mql_events row at the same timestamp."
        q = f"mql_events WHERE trigger_submission_id = '{item.item_id}'"
        lookups.append(
            _lk(
                "Contact on this input",
                "contacts",
                f"contacts WHERE contact_id = '{item.contact_id}'",
                [
                    {
                        "contact_id": item.contact_id,
                        "first_name": item.first_name,
                        "last_name": item.last_name,
                        "email": item.email,
                        "account_id": item.account_id,
                    }
                ],
            )
        )
        if item.account_id:
            lookups.append(
                _lk(
                    "Account owner now and at the MQL date",
                    "accounts",
                    f"accounts WHERE account_id = '{item.account_id}'",
                    [
                        {
                            "account_id": item.account_id,
                            "current_owner": snap.owner_on(item.account_id, A.date()),
                            "owner_at_mql": snap.owner_on(item.account_id, (m.ts if m else item.ts).date()),
                        }
                    ],
                    "accounts.ad_owner holds today's owner; both values are rebuilt as of the moment shown "
                    "by undoing later territory changes.",
                )
            )
        if m:
            observed = f"{m.mql_id} created at {m.ts:%Y-%m-%d %H:%M} UTC (priority {m.priority})."
            lookups.append(
                _lk(
                    "MQL for this submission",
                    "mql_events",
                    q,
                    [
                        {
                            "mql_id": m.mql_id,
                            "mql_timestamp": _iso(m.ts),
                            "contact_id": m.contact_id,
                            "trigger_form_id": m.form_id,
                            "trigger_submission_id": m.submission_id,
                            "source": item.source,
                            "mql_source": m.source,
                            "owner_at_mql": snap.owner_on(item.account_id, m.ts.date()),
                            "current_owner": snap.owner_on(item.account_id, A.date()),
                            "priority": m.priority,
                            "status_today": m.status_today,
                        }
                    ],
                    "source is form_submissions.source (mql_source is mql_events.source); status_today is "
                    "today's value, not the status as of as_of; both owners are accounts.ad_owner rebuilt "
                    "as of the MQL date and as_of.",
                )
            )
        elif code == "freemail_stopped":
            stop = snap.freemail_stop()
            observed = "No MQL exists for this submission."
            lookups.append(_lk("MQL for this submission", "mql_events", q, []))
            lookups.append(
                _lk(
                    "Last MQL from a free-mail contact",
                    "mql_events",
                    "mql_events JOIN contacts WHERE email domain IN (free-mail domains), latest mql_timestamp",
                    {"mql_timestamp": _iso(stop)},
                )
            )
            reason = (
                f"free-mail submissions stopped creating MQLs after {stop:%Y-%m-%d}; treated as intentional"
            )
        elif code == "grace":
            observed = "No MQL yet."
            reason = (
                "Submitted less than 15 minutes before as_of; the platform still has time to create the MQL."
            )
        else:
            observed = "No MQL exists for this submission."
            lookups.append(_lk("MQL for this submission", "mql_events", q, []))
            start = item.ts - OUTAGE_LOOKBACK
            n_recent = snap.mqls_on_form_between(item.form_id or "", start, item.ts)
            lookups.append(
                _lk(
                    "MQLs created on this form in the 14 days before",
                    "mql_events",
                    f"mql_events WHERE trigger_form_id = '{item.form_id}' AND mql_timestamp BETWEEN '{start:%Y-%m-%d %H:%M}' AND '{item.ts:%Y-%m-%d %H:%M}'",
                    n_recent,
                )
            )
            if code == "outage":
                info = snap.outage()[item.item_id]
                lookups.append(
                    _lk(
                        "Submissions on this form with no MQL",
                        "form_submissions",
                        f"form_submissions WHERE form_id = '{item.form_id}' AND no mql_events row",
                        info["unmatched_on_form"],
                        "Counted as of as_of; 3 or more means a form outage.",
                    )
                )
                reason = (
                    f"{item.form_id} created no MQL in the 14 days before this submission, and {info['unmatched_on_form']} "
                    "of its submissions have none: the form no longer feeds MQL creation."
                )
                near = [
                    c
                    for c in snap.changelog
                    if 0 <= (item.ts.date() - datetime.fromisoformat(c["date"]).date()).days <= 30
                    and "form" in c["change"].lower()
                ]
                if near:
                    lookups.append(
                        _lk(
                            "Recent changes touching forms",
                            "marketing_ops_changelog",
                            "marketing_ops_changelog WHERE date <= as_of, last 30 days, mentions forms",
                            near,
                        )
                    )
            else:
                dom = (item.email or "").split("@")[-1]
                free = dom in FREEMAIL_DOMAINS
                reason = (
                    f"No MQL was created, but {item.form_id} still created {n_recent} MQLs in the 14 days before, so it is not a form outage."
                    + (f" The contact uses a free-mail address ({dom})." if free else "")
                )
                if free:
                    lookups.append(
                        _lk(
                            "Contact email domain",
                            "contacts",
                            f"contacts WHERE contact_id = '{item.contact_id}'",
                            {"domain": dom, "free_mail": True},
                        )
                    )
        return expected, observed, reason, lookups

    if m is None:
        return (
            f"{LABELS[step]} follows MQL creation.",
            "Not evaluated.",
            skipped.format(LABELS[step]),
            lookups,
        )

    if step == "routed":
        expected = "A routing_log row assigns an AD who is active and is the account's AD as of the MQL date."
        r = snap.routing.get(m.mql_id)
        lookups.append(
            _lk(
                "Routing row",
                "routing_log",
                f"routing_log WHERE mql_id = '{m.mql_id}'",
                [
                    {
                        "mql_id": m.mql_id,
                        "assigned_to": r.assigned_to,
                        "assigned_at": _iso(r.assigned_at),
                        "assigned_by": r.assigned_by,
                        "reason": r.reason,
                    }
                ]
                if r
                else [],
                None
                if r
                else "No routing_log row for this MQL, so assigned_by and assigned_to are not available.",
            )
        )
        if r is None:
            observed = "No routing row."
            reason = (
                "No routing row exists."
                if s.status == "failed"
                else "Created less than 15 minutes before as_of; routing may still be running."
            )
            return expected, observed, reason, lookups
        end = snap.team_end.get(r.assigned_to)
        lookups.append(
            _lk(
                "team: is the owner active?",
                "team",
                f"team WHERE user_id = '{r.assigned_to}'",
                [
                    {
                        "user_id": r.assigned_to,
                        "end_date": _iso(end),
                        "active_on_mql_date": end is None or end > m.ts.date(),
                    }
                ],
                "Activity is derived from end_date as of the MQL date; team.active describes today and is not used.",
            )
        )
        if item.account_id:
            lookups.append(
                _lk(
                    "territory_changes in force for the account",
                    "territory_changes",
                    f"territory_changes WHERE account_id = '{item.account_id}' AND effective_date <= '{A.date()}'",
                    [
                        {"old_ad": c.old_ad, "new_ad": c.new_ad, "effective_date": _iso(c.effective)}
                        for c in snap.changes.get(item.account_id, [])
                    ],
                )
            )
        observed = f"Assigned to {r.assigned_to} at {r.assigned_at:%Y-%m-%d %H:%M} UTC ({r.reason})."
        if code == "territory":
            c = next(c for c in snap.changes[item.account_id] if c.old_ad == r.assigned_to)
            gone = f" and left on {end}" if end else ""
            reason = (
                f"Assigned to {c.old_ad}{gone}. The territory change {c.old_ad} -> {c.new_ad} took effect on {c.effective}, "
                f"before this MQL ({m.ts:%Y-%m-%d}), but the routing table still sends the account to {c.old_ad}."
            )
        elif code == "sys_queue":
            reason = f"Sent to the unassigned queue (routing reason: {r.reason}): the contact has no account to route by."
        elif code == "owner_inactive":
            reason = f"Assigned to {r.assigned_to}, who left on {end}, before this MQL."
        return expected, observed, reason, lookups

    if step == "notified":
        expected = "A notifications_log row exists and delivered = true."
        nrow = snap.notifications.get(m.mql_id)
        lookups.append(
            _lk(
                "Notification row",
                "notifications_log",
                f"notifications_log WHERE mql_id = '{m.mql_id}'",
                [
                    {
                        "channel": nrow.channel,
                        "recipient": nrow.recipient,
                        "delivered": nrow.delivered,
                        "error": nrow.error,
                        "sent_at": _iso(nrow.sent_at),
                    }
                ]
                if nrow
                else [],
            )
        )
        if nrow is None:
            observed = "No notification row."
            if code == "no_row_import":
                reason = "List imports never post an alert, so the AD was never told about this MQL."
            elif code == "no_row":
                reason = "No alert was logged for this MQL."
            else:
                reason = "Created less than 15 minutes before as_of; the alert may still be on its way."
        elif nrow.delivered:
            observed = (
                f"Delivered to {nrow.channel} for {nrow.recipient} at {nrow.sent_at:%Y-%m-%d %H:%M} UTC."
            )
        else:
            observed = f"Not delivered to {nrow.channel}: {nrow.error}."
            reason = f"Slack rejected the alert for {nrow.recipient} with {nrow.error}."
            ch = [
                x
                for x in snap.notifications.values()
                if x.channel == nrow.channel and 0 <= (nrow.sent_at - x.sent_at).total_seconds() <= 7 * 86400
            ]
            lookups.append(
                _lk(
                    f"Deliveries to {nrow.channel} in the 7 days before",
                    "notifications_log",
                    f"notifications_log WHERE channel = '{nrow.channel}' AND sent_at BETWEEN '{nrow.sent_at - OUTAGE_LOOKBACK / 2:%Y-%m-%d %H:%M}' AND '{nrow.sent_at:%Y-%m-%d %H:%M}'",
                    {"delivered": sum(x.delivered for x in ch), "failed": sum(not x.delivered for x in ch)},
                )
            )
        return expected, observed, reason, lookups

    # sales_activity and status_updated share the response window
    w = snap.worked.get(m.mql_id)
    wtxt = f"{wend:%Y-%m-%d %H:%M} UTC"
    if step == "sales_activity":
        expected = f"An AD logs activity on the MQL's own contact, or the status moves, by {wtxt}."
        acts = snap.activity_between(item.contact_id, m.ts, min(wend, A))
        lookups.append(
            _lk(
                "Activity on the MQL's contact in the window",
                "ad_activity",
                f"ad_activity WHERE contact_id = '{item.contact_id}' AND timestamp BETWEEN '{m.ts:%Y-%m-%d %H:%M}' AND '{min(wend, A):%Y-%m-%d %H:%M}'",
                [{"timestamp": _iso(a.ts), "type": a.type, "user_id": a.user_id} for a in acts[:5]],
            )
        )
        if code == "ok_activity":
            observed = f"{acts[0].user_id} logged a {acts[0].type} at {acts[0].ts:%Y-%m-%d %H:%M} UTC."
        elif code == "ok_status":
            observed = f"Status moved to {w.new_status} at {w.changed_at:%Y-%m-%d %H:%M} UTC."
        elif code == "window_open":
            observed = "No activity yet."
            reason = f"The response window is open until {wtxt}."
        else:
            observed = "No activity and no status change inside the window."
            reason = f"Nobody logged work on this contact by {wtxt}."
        return expected, observed, reason, lookups

    expected = f"The status moves off MQL by {wtxt}."
    lookups.append(
        _lk(
            "First status change off MQL",
            "mql_status_history",
            f"mql_status_history WHERE mql_id = '{m.mql_id}' AND new_status <> 'MQL' AND changed_at <= '{A:%Y-%m-%d %H:%M}'",
            [
                {
                    "new_status": w.new_status,
                    "changed_at": _iso(w.changed_at),
                    "changed_by_user": w.changed_by_user,
                }
            ]
            if w
            else [],
            "Status as of the as_of moment is rebuilt from the history; mql_events.status_today is not used.",
        )
    )
    if code == "ok":
        observed = f"Status moved to {w.new_status} at {w.changed_at:%Y-%m-%d %H:%M} UTC."
    elif code == "window_open":
        observed = "Still MQL."
        reason = f"The response window is open until {wtxt}."
    elif code == "late":
        observed = f"Status moved to {w.new_status} at {w.changed_at:%Y-%m-%d %H:%M} UTC, after the window."
        reason = f"The window closed at {wtxt}; the weekly report counts it as not worked."
    else:
        observed = "Still MQL at the end of the window."
        reason = f"The status never moved off MQL by {wtxt}."
    if (
        step == "status_updated"
        and s.status == "failed"
        and snap.activity_between(item.contact_id, m.ts, wend)
    ):
        reason = (
            reason or ""
        ) + " An AD did log work on the contact: the work was done but the status was not updated."
    return expected, observed, reason, lookups
