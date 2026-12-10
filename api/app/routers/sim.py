"""OWNER: Session 1 (data). Replace the mock with the real clock, `advance` (calls the engine's run_tick) and `reset`."""

from fastapi import APIRouter

from app import mock
from app.schemas import AdvanceRequest, AdvanceResult, SimState

router = APIRouter(prefix="/api/sim", tags=["sim"])


@router.get("", response_model=SimState)
def get_sim() -> SimState:
    return mock.sim_state()


@router.post("/advance", response_model=AdvanceResult)
def advance(req: AdvanceRequest) -> AdvanceResult:
    return AdvanceResult(
        sim=mock.sim_state(), ticks_run=0, incidents_opened=0, incidents_resolved=0, alerts_sent=0
    )


@router.post("/reset", response_model=SimState)
def reset() -> SimState:
    return mock.sim_state()
