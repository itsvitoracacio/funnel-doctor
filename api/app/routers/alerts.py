"""OWNER: Session 3 (agent and delivery). Reads alert_deliveries."""

from datetime import datetime
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends

from app.db import get_conn
from app.schemas import AlertDelivery

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertDelivery])
def list_alerts(
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
    as_of: datetime | None = None,
    incident_id: str | None = None,
    channel: str | None = None,
) -> list[AlertDelivery]:
    # Deliveries at or before `as_of` (default: the frontier), newest first. System alerts have no virtual time
    # and are always visible. (A comment, not a docstring: a docstring would change docs/openapi.json.)
    rows = conn.execute(
        "SELECT delivery_id, incident_id, kind, channel, target, virtual_at, sent_at_real, status, error "
        "FROM alert_deliveries "
        "WHERE (virtual_at IS NULL OR virtual_at <= COALESCE(%s, (SELECT frontier FROM sim_state WHERE id = 1))) "
        "AND (%s::text IS NULL OR incident_id = %s) AND (%s::text IS NULL OR channel = %s) "
        "ORDER BY COALESCE(virtual_at, sent_at_real) DESC, delivery_id DESC",
        (as_of, incident_id, incident_id, channel, channel),
    ).fetchall()
    return [AlertDelivery(**r) for r in rows]
