"""OWNER: Session 1 (data). Replace the mock with queries over the raw tables."""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter

from app import mock
from app.schemas import MqlRow, WeeklyCheck, WeeklyReport

router = APIRouter(prefix="/api/weekly", tags=["weekly"])


@router.get("", response_model=WeeklyReport)
def weekly(as_of: datetime | None = None) -> WeeklyReport:
    t = as_of or mock.FRONTIER
    return WeeklyReport(
        as_of=t,
        points=mock.weekly_points(t),
        definitions={"reported": "mock", "recomputed": "mock", "corrected": "mock"},
    )


@router.get("/verify", response_model=list[WeeklyCheck])
def verify(as_of: datetime | None = None) -> list[WeeklyCheck]:
    return mock.weekly_checks(as_of or mock.FRONTIER)


@router.get("/{week_start}/mqls", response_model=list[MqlRow])
def week_mqls(
    week_start: date, series: Literal["created", "worked"] = "created", as_of: datetime | None = None
) -> list[MqlRow]:
    return []
