"""OWNER: Session 3. Sends an alert through every notifier and records each attempt. Scaffold stubs."""

from datetime import datetime

import psycopg

from app.agent.interface import AlertKind
from app.schemas import AlertDelivery, Diagnosis, IncidentDetail


def dispatch(
    conn: psycopg.Connection,
    incident: IncidentDetail,
    diagnosis: Diagnosis,
    kind: AlertKind,
    virtual_at: datetime,
    *,
    deliver: bool = True,
) -> list[AlertDelivery]:
    """Compose with the alert writer, send via get_notifiers(), write one alert_deliveries row per attempt.
    If Slack fails, still send the email and record both. `deliver=False` records dry_run rows only."""
    return []


def deliveries_for(conn: psycopg.Connection, incident_id: str, as_of: datetime) -> list[AlertDelivery]:
    return []
