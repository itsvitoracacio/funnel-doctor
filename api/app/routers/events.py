"""OWNER: Session 2 (detection). Replace the mock with the real pipeline trace."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app import mock
from app.schemas import EventDetail, EventsPage, Step, Verdict

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=EventsPage)
def list_events(
    as_of: datetime | None = None,
    verdict: Verdict | None = None,
    step: Step | None = None,
    cause_id: str | None = None,
    q: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> EventsPage:
    items = mock.events(as_of or mock.FRONTIER, cause_id=cause_id, verdict=verdict)
    if step:
        items = [e for e in items if e.failed_step == step]
    if q:
        items = [
            e for e in items if q.lower() in f"{e.item_id} {e.contact_email} {e.form_id} {e.mql_id}".lower()
        ]
    return EventsPage(items=items[offset : offset + limit], total=len(items), offset=offset, limit=limit)


@router.get("/{item_id}", response_model=EventDetail)
def get_event(item_id: str, as_of: datetime | None = None) -> EventDetail:
    d = mock.event_detail(item_id, as_of or mock.FRONTIER)
    if d is None:
        raise HTTPException(404, "event not found at this as_of")
    return d
