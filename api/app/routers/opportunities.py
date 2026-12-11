"""GET /api/opportunities: per week, the inputs worked on with no status change. Owner: Session 2.

The response models live here until the director moves them to `schemas.py` (docs/requests/s2-to-director-opportunities-schema.md).
"""

from datetime import datetime

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.data.weekly import weeks_as_of
from app.engine.opportunities import opportunities
from app.engine.read import incident_for, incident_ids_for, incident_index
from app.pipeline.source import load_snapshot
from app.pipeline.trace import to_summary
from app.routers.events import CONN, _utc
from app.schemas import EventSummary

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])


class OpportunityWeek(BaseModel):
    week_start: datetime = Field(description="Monday 00:00 UTC of the week of the MQL")
    count: int = Field(description="Inputs with sales activity in the window and no status change")
    sample_items: list[EventSummary] = Field(default=[], description="Up to 5, earliest first")


class Opportunities(BaseModel):
    weeks: list[OpportunityWeek]
    total: int


@router.get("", response_model=Opportunities)
def get_opportunities(as_of: datetime | None = None, conn: psycopg.Connection | None = CONN) -> Opportunities:
    if conn is None:
        return Opportunities(weeks=[], total=0)
    at = _utc(as_of, conn)
    snap = load_snapshot(conn, at)
    rows = opportunities(snap, weeks_as_of(conn, at))
    index = incident_index(conn, at)
    weeks = [
        OpportunityWeek(
            week_start=w.week_start,
            count=w.count,
            sample_items=[to_summary(t, incident_for(t, index), incident_ids_for(t, index)) for t in w.items],
        )
        for w in rows
    ]
    return Opportunities(weeks=weeks, total=sum(w.count for w in weeks))
