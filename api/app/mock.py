"""Fixtures for the scaffold. Realistic, taken from the EDA, NOT computed from the database.

Each router replaces its calls into this module with real code when its owning session finishes.
Nothing outside routers/ should import this.
"""

from datetime import UTC, date, datetime, timedelta

from app.constants import SIM_END, SIM_START
from app.pipeline.trace import health_outcome
from app.schemas import (
    AlertDelivery,
    Diagnosis,
    EventDetail,
    EventSummary,
    IncidentDetail,
    IncidentSummary,
    Lookup,
    SimState,
    SlaStatus,
    StepResult,
    TimelineEntry,
    WeekCounts,
    WeeklyCheck,
    WeeklyPoint,
)


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


FRONTIER = _dt("2026-09-30T23:59:00")


def sim_state() -> SimState:
    return SimState(sim_start=SIM_START, sim_end=SIM_END, frontier=FRONTIER, tick_seconds=86400)


# ---------- weekly: (week_start, created, worked, never_mql_1a, worked_cause5) from the EDA ----------
_W = [
    ("2026-03-30", 27, 12, 0, 2),
    ("2026-04-06", 37, 18, 0, 1),
    ("2026-04-13", 43, 15, 0, 3),
    ("2026-04-20", 58, 26, 0, 3),
    ("2026-04-27", 38, 12, 0, 1),
    ("2026-05-04", 40, 13, 0, 2),
    ("2026-05-11", 46, 21, 0, 1),
    ("2026-05-18", 124, 19, 0, 2),
    ("2026-05-25", 49, 25, 0, 3),
    ("2026-06-01", 41, 18, 0, 2),
    ("2026-06-08", 46, 16, 0, 4),
    ("2026-06-15", 37, 12, 0, 1),
    ("2026-06-22", 40, 17, 0, 1),
    ("2026-06-29", 38, 13, 0, 5),
    ("2026-07-06", 38, 15, 0, 5),
    ("2026-07-13", 45, 17, 0, 5),
    ("2026-07-20", 38, 18, 0, 5),
    ("2026-07-27", 33, 10, 0, 6),
    ("2026-08-03", 28, 6, 4, 3),
    ("2026-08-10", 29, 11, 6, 2),
    ("2026-08-17", 28, 3, 10, 1),
    ("2026-08-24", 34, 5, 6, 1),
    ("2026-08-31", 36, 4, 4, 1),
    ("2026-09-07", 42, 8, 4, 1),
    ("2026-09-14", 41, 3, 7, 3),
    ("2026-09-21", 30, 5, 6, 1),
    ("2026-09-28", 21, 5, 1, 2),
]


def _counts(c: int, w: int) -> WeekCounts:
    return WeekCounts(created=c, worked=w, worked_pct=round(100 * w / c, 1) if c else 0.0)


def weekly_points(as_of: datetime) -> list[WeeklyPoint]:
    out = []
    for ws, c, w, c1a, c5 in _W:
        start = _dt(ws + "T00:00:00")
        if start > as_of:
            continue
        ended = start + timedelta(days=7) <= as_of
        final = start + timedelta(days=14) <= as_of
        out.append(
            WeeklyPoint(
                week_start=date.fromisoformat(ws),
                status="final" if final else "window_open",
                reported=_counts(c, w) if ended else None,
                recomputed=_counts(c, w),
                corrected=_counts(c + c1a, w + c5),
            )
        )
    return out


def weekly_checks(as_of: datetime) -> list[WeeklyCheck]:
    out = []
    for p in weekly_points(as_of):
        if p.reported is None:
            continue
        for m in ("created", "worked"):
            r, c = getattr(p.reported, m), getattr(p.recomputed, m)
            out.append(
                WeeklyCheck(
                    week_start=p.week_start, metric=m, reported=r, recomputed=c, diff=r - c, ok=r == c
                )
            )
    return out


# ---------- incidents ----------
def _sla(opened: datetime, ack_h: int, res_h: int, as_of: datetime) -> SlaStatus:
    a, r = opened + timedelta(hours=ack_h), opened + timedelta(hours=res_h)
    return SlaStatus(ack_due_at=a, resolve_due_at=r, ack_breached=as_of > a, resolve_breached=as_of > r)


_INC = [
    (
        "INC-1a-frm_demo_v2",
        "1a",
        "frm_demo_v2",
        "mql_created",
        "v2 demo form submissions never become MQLs",
        "critical",
        "2026-08-06T00:00:00",
        4,
        24,
        10,
        340_000.0,
    ),
    (
        "INC-2b-AD-NA-02",
        "2b",
        "AD-NA-02",
        "routed",
        "MQLs routed to AD-NA-02, who left on 2026-09-01",
        "high",
        "2026-09-02T00:00:00",
        24,
        72,
        12,
        410_000.0,
    ),
    (
        "INC-3a-mql-emea",
        "3a",
        "#mql-emea",
        "notified",
        "Alerts to #mql-emea fail with channel_not_found",
        "critical",
        "2026-08-19T00:00:00",
        4,
        24,
        20,
        690_000.0,
    ),
]
_DIAG = {
    "1a": Diagnosis(
        reason="Submissions on frm_demo_v2 and frm_contact_v2 have produced no MQL since 2026-08-05.",
        root_cause="The 2026-08-04 CMS migration rebuilt the forms with new IDs; the MQL rule still matches the v1 IDs.",
        probable_solution="Add the v2 form IDs to the MQL creation rule and backfill the missed submissions.",
        confidence=0.9,
        source="template",
    ),
    "2b": Diagnosis(
        reason="MQLs for moved accounts are assigned to an AD who left.",
        root_cause="FY27 territory changes moved 30 accounts on 2026-09-01; the routing table was not updated.",
        probable_solution="Apply territory_changes to the routing table and reassign the open MQLs.",
        confidence=0.9,
        source="template",
    ),
    "3a": Diagnosis(
        reason="Every alert to #mql-emea since 2026-08-18 failed.",
        root_cause="IT archived the inactive channel #mql-emea; Slack returns channel_not_found.",
        probable_solution="Restore #mql-emea or point EMEA alerts at a live channel, then resend the missed alerts.",
        confidence=0.9,
        source="template",
    ),
}


def _incident_summary(row, as_of: datetime) -> IncidentSummary | None:
    iid, cause, ent, step, title, sev, opened, ack_h, res_h, n, val = row
    o = _dt(opened)
    if o > as_of:
        return None
    return IncidentSummary(
        incident_id=iid,
        cause_id=cause,
        entity_key=ent,
        step=step,
        title=title,
        severity=sev,
        status="open",
        opened_at=o,
        affected_count=max(1, int(n * min(1, (as_of - o).days / 40 + 0.2))),
        value_at_stake_usd=val,
        sla=_sla(o, ack_h, res_h, as_of),
    )


def incidents(as_of: datetime) -> list[IncidentSummary]:
    return [s for r in _INC if (s := _incident_summary(r, as_of))]


def incident_detail(incident_id: str, as_of: datetime) -> IncidentDetail | None:
    for r in _INC:
        s = _incident_summary(r, as_of)
        if s and s.incident_id == incident_id:
            return IncidentDetail(
                **s.model_dump(),
                diagnosis=_DIAG[s.cause_id],
                sample_items=events(as_of, cause_id=s.cause_id)[:3],
                deliveries=[
                    AlertDelivery(
                        delivery_id=1,
                        incident_id=s.incident_id,
                        kind="opened",
                        channel="slack",
                        target="#funnel-doctor-alerts",
                        virtual_at=s.opened_at,
                        sent_at_real=datetime.now(UTC),
                        status="dry_run",
                    )
                ],
                timeline=[
                    TimelineEntry(at=s.opened_at, kind="detected", detail={"rule": f"R-{s.cause_id}"}),
                    TimelineEntry(at=s.opened_at, kind="alert_sent", detail={"channel": "slack"}),
                ],
            )
    return None


# ---------- events ----------
def _steps(**kw):
    base = dict(
        capture="ok", mql_created="ok", routed="ok", notified="ok", sales_activity="ok", status_updated="ok"
    )
    base.update(kw)
    return base


_EV = [
    (
        "S00001",
        "form_submission",
        "2026-04-01T08:12:57",
        "frm_demo_v1",
        "Demo request",
        "M00001",
        "AD-NA-01",
        "P1",
        _steps(),
        "healthy",
        None,
        None,
        None,
    ),
    (
        "S01101",
        "form_submission",
        "2026-08-06T10:00:00",
        "frm_demo_v2",
        "Demo request (v2)",
        None,
        None,
        None,
        _steps(
            mql_created="failed",
            routed="skipped",
            notified="skipped",
            sales_activity="skipped",
            status_updated="skipped",
        ),
        "failed",
        "mql_created",
        "1a",
        "INC-1a-frm_demo_v2",
    ),
    (
        "S01102",
        "form_submission",
        "2026-09-03T14:20:00",
        "frm_webinar_reg",
        "Webinar registration",
        "M01050",
        "AD-NA-02",
        "P2",
        _steps(routed="failed", notified="ok", sales_activity="failed", status_updated="failed"),
        "failed",
        "routed",
        "2b",
        "INC-2b-AD-NA-02",
    ),
    (
        "S01103",
        "form_submission",
        "2026-08-25T09:30:00",
        "frm_gated_sanctions_report",
        "Gated: Sanctions report",
        "M01020",
        "AD-EMEA-02",
        "P2",
        _steps(notified="failed", sales_activity="failed", status_updated="failed"),
        "failed",
        "notified",
        "3a",
        "INC-3a-mql-emea",
    ),
    (
        "S01104",
        "form_submission",
        "2026-09-29T16:00:00",
        "frm_webinar_reg",
        "Webinar registration",
        "M01100",
        "AD-APAC-01",
        "P2",
        _steps(sales_activity="pending", status_updated="pending"),
        "in_progress",
        None,
        None,
        None,
    ),
    (
        "M00900",
        "list_import",
        "2026-05-19T10:00:00",
        None,
        "Summit badge-scan import",
        "M00900",
        "AD-NA-03",
        "P2",
        _steps(capture="ok", notified="failed", sales_activity="failed", status_updated="failed"),
        "failed",
        "notified",
        "generic:notified",
        None,
    ),
]


def _event(row) -> EventSummary:
    iid, typ, ts, form, fname, mql, owner, prio, steps, verdict, fstep, cause, inc = row
    t = _dt(ts)
    health, outcome = health_outcome(steps)
    return EventSummary(
        item_id=iid,
        item_type=typ,
        timestamp=t,
        contact_id="P" + iid[-4:],
        contact_email=f"person{iid[-4:]}@example.com",
        account_id="A1384",
        account_name="Example Bank",
        form_id=form,
        form_name=fname,
        mql_id=mql,
        assigned_to=owner,
        priority=prio,
        window_end=(t + timedelta(hours=24 if prio == "P1" else 168)) if prio else None,
        steps=steps,
        verdict=verdict,
        health=health,
        outcome=outcome,
        failed_step=fstep,
        cause_id=cause,
        incident_id=inc,
    )


def events(as_of: datetime, *, cause_id: str | None = None, verdict: str | None = None) -> list[EventSummary]:
    out = [_event(r) for r in _EV if _dt(r[2]) <= as_of]
    if cause_id:
        out = [e for e in out if e.cause_id == cause_id]
    if verdict:
        out = [e for e in out if e.verdict == verdict]
    return out


_LABEL = {
    "capture": "Captured",
    "mql_created": "MQL created",
    "routed": "Routed",
    "notified": "AD notified",
    "sales_activity": "Sales activity",
    "status_updated": "Status updated",
}


def event_detail(item_id: str, as_of: datetime) -> EventDetail | None:
    for r in _EV:
        e = _event(r)
        if e.item_id != item_id or e.timestamp > as_of:
            continue
        detail = []
        for step, status in e.steps.items():
            lookups, reason = [], None
            if status == "failed" and step == "routed":
                reason = "Assigned to AD-NA-02, who left on 2026-09-01."
                lookups = [
                    Lookup(
                        name="team: is the owner active?",
                        source_table="team",
                        query="team WHERE user_id = 'AD-NA-02'",
                        result=[{"user_id": "AD-NA-02", "active": False, "end_date": "2026-09-01"}],
                    ),
                    Lookup(
                        name="territory_changes for the account",
                        source_table="territory_changes",
                        query="territory_changes WHERE account_id = 'A1384'",
                        result=[{"old_ad": "AD-NA-02", "new_ad": "AD-NA-01", "effective_date": "2026-09-01"}],
                    ),
                ]
            elif status == "failed" and step == "notified":
                reason = "Slack returned channel_not_found for #mql-emea."
                lookups = [
                    Lookup(
                        name="notification delivery",
                        source_table="notifications_log",
                        query=f"notifications_log WHERE mql_id = '{e.mql_id}'",
                        result=[{"channel": "#mql-emea", "delivered": False, "error": "channel_not_found"}],
                    )
                ]
            elif status == "failed" and step == "mql_created":
                reason = "No MQL exists for this submission; frm_demo_v2 is not in the MQL rule."
                lookups = [
                    Lookup(
                        name="MQL for this submission",
                        source_table="mql_events",
                        query=f"mql_events WHERE trigger_submission_id = '{e.item_id}'",
                        result=[],
                    )
                ]
            detail.append(
                StepResult(
                    step=step,
                    label=_LABEL[step],
                    status=status,
                    at=e.timestamp if status == "ok" else None,
                    expected=f"{_LABEL[step]} within the response window",
                    observed="mock",
                    reason=reason,
                    cause_id=e.cause_id if status == "failed" else None,
                    lookups=lookups,
                )
            )
        return EventDetail(**e.model_dump(), steps_detail=detail)
    return None
