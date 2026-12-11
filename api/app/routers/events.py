"""Events: the inputs list (six steps per row) and the per-input trace. Owner: Session 2.

Served from the real pipeline when a database is configured; without DATABASE_URL (CI) the scaffold mock answers.
"""

from collections import Counter
from datetime import UTC, date, datetime, timedelta

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from app import mock
from app.config import get_settings
from app.constants import SIM_END, SIM_START
from app.db import get_conn
from app.engine.read import frontier, incident_for, incident_ids_for, incident_index, incident_summary
from app.pipeline.source import load_snapshot
from app.pipeline.trace import check_results, describe_steps, to_summary, trace_all
from app.schemas import ActivitySeries, DailyActivity, EventDetail, EventsPage, Step, Verdict

router = APIRouter(prefix="/api/events", tags=["events"])


def _conn():
    """A connection when a database is configured, else None (the mock serves)."""
    if not get_settings().database_url:
        yield None
        return
    yield from get_conn()


CONN = Depends(_conn)


def _utc(as_of: datetime | None, conn: psycopg.Connection) -> datetime:
    if as_of is None:
        return frontier(conn)
    return as_of.replace(tzinfo=UTC) if as_of.tzinfo is None else as_of.astimezone(UTC)


@router.get("", response_model=EventsPage)
def list_events(
    as_of: datetime | None = None,
    verdict: Verdict | None = None,
    step: Step | None = None,
    cause_id: str | None = None,
    q: str | None = None,
    day: date | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    conn: psycopg.Connection | None = CONN,
) -> EventsPage:
    # Newest first. `step` matches the first failed step; `cause_id` matches an input whose first failed step has
    # that cause, never one that only has it later (generic:status_updated lists only inputs that stop there).
    if conn is None:
        items = mock.events(as_of or mock.FRONTIER, cause_id=cause_id, verdict=verdict)
        if step:
            items = [e for e in items if e.failed_step == step]
        if day:
            items = [e for e in items if e.timestamp.date() == day]
        if q:
            items = [
                e
                for e in items
                if q.lower() in f"{e.item_id} {e.contact_email} {e.form_id} {e.mql_id}".lower()
            ]
        return EventsPage(items=items[offset : offset + limit], total=len(items), offset=offset, limit=limit)

    at = _utc(as_of, conn)
    traces = list(trace_all(load_snapshot(conn, at)).values())
    traces.sort(key=lambda t: (t.item.ts, t.item.item_id), reverse=True)
    if verdict:
        traces = [t for t in traces if t.verdict == verdict]
    if step:
        traces = [t for t in traces if t.failed_step == step]
    if cause_id:
        traces = [t for t in traces if t.cause_id == cause_id]
    if day:
        traces = [t for t in traces if t.item.ts.date() == day]
    if q:
        needle = q.lower()
        traces = [
            t
            for t in traces
            if needle
            in f"{t.item.item_id} {t.item.email} {t.item.form_id} {t.item.mql.mql_id if t.item.mql else ''}".lower()
        ]
    page = traces[offset : offset + limit]
    index = incident_index(conn, at)
    return EventsPage(
        items=[to_summary(t, incident_for(t, index), incident_ids_for(t, index)) for t in page],
        total=len(traces),
        offset=offset,
        limit=limit,
    )


@router.get("/activity", response_model=ActivitySeries)
def activity(as_of: datetime | None = None, conn: psycopg.Connection | None = CONN) -> ActivitySeries:
    """Daily counts of inputs by verdict, plus incidents opened and alerts dispatched, for the Monitor chart."""
    days: list[date] = []
    d = SIM_START.date()
    while d < SIM_END.date():
        days.append(d)
        d += timedelta(days=1)
    if conn is None:
        at = as_of or mock.FRONTIER
        by: Counter = Counter((e.timestamp.date(), e.verdict) for e in mock.events(at))
        opened: Counter = Counter()
        sent: Counter = Counter()
    else:
        at = _utc(as_of, conn)
        by = Counter((t.item.ts.date(), t.verdict) for t in trace_all(load_snapshot(conn, at)).values())
        opened = Counter(
            r["day"]
            for r in conn.execute("SELECT opened_at::date AS day FROM incidents WHERE opened_at <= %s", (at,))
        )
        sent = Counter(
            r["day"]
            for r in conn.execute(
                "SELECT DISTINCT incident_id, kind, virtual_at::date AS day FROM alert_deliveries"
                " WHERE virtual_at <= %s AND status <> 'failed'",
                (at,),
            )
        )
    return ActivitySeries(
        as_of=at,
        days=[
            DailyActivity(
                day=x,
                healthy=by[(x, "healthy")],
                in_progress=by[(x, "in_progress")],
                failed=by[(x, "failed")],
                incidents_opened=opened[x],
                alerts_sent=sent[x],
            )
            for x in days
        ],
    )


@router.get("/{item_id}", response_model=EventDetail)
def get_event(
    item_id: str, as_of: datetime | None = None, conn: psycopg.Connection | None = CONN
) -> EventDetail:
    if conn is None:
        d = mock.event_detail(item_id, as_of or mock.FRONTIER)
    else:
        at = _utc(as_of, conn)
        snap = load_snapshot(conn, at)
        t = trace_all(snap).get(item_id)
        if t is None and item_id.startswith("M"):  # an MQL id finds the input that created it
            t = next(
                (x for x in trace_all(snap).values() if x.item.mql and x.item.mql.mql_id == item_id), None
            )
        d = None
        if t is not None:
            idx = incident_index(conn, at)
            iid = incident_for(t, idx)
            d = EventDetail(
                **to_summary(t, iid, incident_ids_for(t, idx)).model_dump(),
                steps_detail=describe_steps(snap, t),
                check_results=check_results(snap, t),
                incident=incident_summary(conn, iid, at) if iid else None,
            )
    if d is None:
        raise HTTPException(404, "event not found at this as_of")
    return d
