"""OWNER: Session 3 (agent and delivery). Reads alert_deliveries."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends

from app.config import get_settings
from app.db import get_conn
from app.schemas import AlertDelivery

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _conn_or_none() -> Iterator[psycopg.Connection | None]:
    """No DATABASE_URL (CI, a fresh checkout): yield None and let the endpoint serve the scaffold mock."""
    if not get_settings().database_url:
        yield None
        return
    yield from get_conn()


@router.get("", response_model=list[AlertDelivery])
def list_alerts(
    conn: Annotated[psycopg.Connection | None, Depends(_conn_or_none)],
    as_of: datetime | None = None,
    incident_id: str | None = None,
    channel: str | None = None,
) -> list[AlertDelivery]:
    # Deliveries at or before `as_of` (default: the frontier), newest first. System alerts have no virtual time
    # and are always visible. (A comment, not a docstring: a docstring would change docs/openapi.json.)
    if conn is None:
        return [
            AlertDelivery(
                delivery_id=1,
                incident_id="INC-3a-mql-emea",
                kind="opened",
                channel="slack",
                target="#funnel-doctor-alerts",
                virtual_at=datetime(2026, 8, 19, tzinfo=UTC),
                sent_at_real=datetime.now(UTC),
                status="dry_run",
            )
        ]
    rows = conn.execute(
        "SELECT delivery_id, incident_id, kind, channel, target, virtual_at, sent_at_real, status, error "
        "FROM alert_deliveries "
        "WHERE (virtual_at IS NULL OR virtual_at <= COALESCE(%s, (SELECT frontier FROM sim_state WHERE id = 1))) "
        "AND (%s::text IS NULL OR incident_id = %s) AND (%s::text IS NULL OR channel = %s) "
        "ORDER BY COALESCE(virtual_at, sent_at_real) DESC, delivery_id DESC",
        (as_of, incident_id, incident_id, channel, channel),
    ).fetchall()
    return [AlertDelivery(**r) for r in rows]
