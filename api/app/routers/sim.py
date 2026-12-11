"""OWNER: Session 1 (data). The virtual clock: read it, advance it (drives detection), reset it."""

from fastapi import APIRouter

from app import sim
from app.db import Conn
from app.schemas import AdvanceRequest, AdvanceResult, SimState

router = APIRouter(prefix="/api/sim", tags=["sim"])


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
