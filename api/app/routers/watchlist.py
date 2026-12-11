"""Watchlist API (SPEC 12 step 4). Owner: Session 3. Without DATABASE_URL (CI) the list is empty. In seeded mode the
table stays empty: the watchlist belongs to learning mode."""

from datetime import UTC, datetime
from typing import Literal

import psycopg
from fastapi import APIRouter

from app.engine import read
from app.learning import watch
from app.routers.events import CONN
from app.schemas import WatchItem

router = APIRouter(prefix="/api", tags=["learning"])


@router.get("/watchlist", response_model=list[WatchItem])
def list_watchlist(
    as_of: datetime | None = None,
    status: Literal["suspected", "promoted", "dismissed"] | None = None,
    conn: psycopg.Connection | None = CONN,
) -> list[WatchItem]:
    if conn is None:
        return []
    at = read.frontier(conn) if as_of is None else as_of.replace(tzinfo=as_of.tzinfo or UTC).astimezone(UTC)
    return watch.list_(conn, at, status)
