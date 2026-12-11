"""Incidents: list and detail at any as_of, plus acknowledge and resolve. Owner: Session 2.

Served from the real tables when a database is configured; without DATABASE_URL (CI) the scaffold mock answers.
Acknowledge and resolve stamp the simulation frontier (virtual time) and write to the timeline; they send no alert.
"""

from datetime import UTC, datetime, timedelta

import psycopg
from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb

from app import mock
from app.engine import read
from app.learning.store import MONITORING_DAYS
from app.routers.events import CONN
from app.schemas import IncidentAction, IncidentDetail, IncidentStatus, IncidentSummary

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


def _at(as_of: datetime | None, conn: psycopg.Connection) -> datetime:
    if as_of is None:
        return read.frontier(conn)
    return as_of.replace(tzinfo=UTC) if as_of.tzinfo is None else as_of.astimezone(UTC)


@router.get("", response_model=list[IncidentSummary])
def list_incidents(
    as_of: datetime | None = None,
    status: IncidentStatus | None = None,
    conn: psycopg.Connection | None = CONN,
) -> list[IncidentSummary]:
    if conn is None:
        return [i for i in mock.incidents(as_of or mock.FRONTIER) if status is None or i.status == status]
    return read.list_incidents(conn, _at(as_of, conn), status)


@router.get("/{incident_id}", response_model=IncidentDetail)
def get_incident(
    incident_id: str, as_of: datetime | None = None, conn: psycopg.Connection | None = CONN
) -> IncidentDetail:
    d = (
        mock.incident_detail(incident_id, as_of or mock.FRONTIER)
        if conn is None
        else read.incident_detail(conn, incident_id, _at(as_of, conn))
    )
    if d is None:
        raise HTTPException(404, "incident not found at this as_of")
    return d


def _act(
    conn: psycopg.Connection, incident_id: str, kind: str, note: str | None, actor: str | None
) -> IncidentDetail:
    row = conn.execute("SELECT * FROM incidents WHERE incident_id = %s FOR UPDATE", (incident_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "incident not found")
    at = max(read.frontier(conn), row["opened_at"])
    who = (actor or "").strip() or "unknown"
    detail = {"actor": who, **({"note": note} if note else {})}
    if kind == "acknowledge" and row["acknowledged_at"] is None and row["resolved_at"] is None:
        conn.execute(
            "UPDATE incidents SET acknowledged_at = %s, acknowledged_by = %s WHERE incident_id = %s",
            (at, who, incident_id),
        )
        conn.execute(
            "INSERT INTO incident_events (incident_id, at, kind, detail) VALUES (%s, %s, 'acknowledged', %s)",
            (incident_id, at, Jsonb(detail)),
        )
    if kind == "resolve" and row["resolved_at"] is None:
        until = at + timedelta(days=MONITORING_DAYS)  # a person's resolve starts the monitoring days
        conn.execute(
            "UPDATE incidents SET resolved_at = %s, resolution_kind = 'manual', resolved_by = %s, "
            "monitoring_until = %s WHERE incident_id = %s",
            (at, who, until, incident_id),
        )
        conn.execute(
            "INSERT INTO incident_events (incident_id, at, kind, detail) VALUES (%s, %s, 'resolved', %s)",
            (incident_id, at, Jsonb({"kind": "manual", "monitoring_until": until.isoformat(), **detail})),
        )
    return read.incident_detail(conn, incident_id, at)


@router.post("/{incident_id}/acknowledge", response_model=IncidentDetail)
def acknowledge(
    incident_id: str, body: IncidentAction | None = None, conn: psycopg.Connection | None = CONN
) -> IncidentDetail:
    if conn is None:
        return get_incident(incident_id, None, None)
    return _act(conn, incident_id, "acknowledge", body.note if body else None, body.actor if body else None)


@router.post("/{incident_id}/resolve", response_model=IncidentDetail)
def resolve(
    incident_id: str, body: IncidentAction | None = None, conn: psycopg.Connection | None = CONN
) -> IncidentDetail:
    if conn is None:
        return get_incident(incident_id, None, None)
    return _act(conn, incident_id, "resolve", body.note if body else None, body.actor if body else None)
