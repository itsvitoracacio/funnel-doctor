"""OWNER: Session 1 (data). The virtual clock: read it, advance it (drives detection), reset it."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import sim
from app.db import Conn
from app.schemas import AdvanceRequest, AdvanceResult, SimState

router = APIRouter(prefix="/api/sim", tags=["sim"])


class RewindRequest(BaseModel):
    to: datetime = Field(
        description="A date (YYYY-MM-DD) or a full timestamp; the UTC date part is the day to go back to. The frontier lands on 23:59:59 UTC of that day"
    )


@router.get("", response_model=SimState)
def get_sim(conn: Conn) -> SimState:
    return sim.get_state(conn)


@router.post("/advance", response_model=AdvanceResult)
def advance(conn: Conn, req: AdvanceRequest) -> AdvanceResult:
    state, c = sim.advance(conn, req.to, req.deliver, req.auto_approve)
    return AdvanceResult(
        sim=state,
        ticks_run=c.ticks_run,
        incidents_opened=c.incidents_opened,
        incidents_resolved=c.incidents_resolved,
        alerts_sent=c.alerts_sent,
    )


@router.post("/reset", response_model=SimState)
def reset(conn: Conn) -> SimState:
    return sim.reset(conn)


# Erases everything derived after the end of day `to` (SPEC 2). Works in every environment.
@router.post("/rewind", response_model=SimState)
def rewind(conn: Conn, req: RewindRequest) -> SimState:
    try:
        return sim.rewind(conn, req.to)
    except sim.RewindError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
