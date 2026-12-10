"""OWNER: Session 2 (detection). Replace the mock with real incident reads and the ack/resolve actions."""

from datetime import datetime

from fastapi import APIRouter, HTTPException

from app import mock
from app.schemas import IncidentAction, IncidentDetail, IncidentStatus, IncidentSummary

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentSummary])
def list_incidents(
    as_of: datetime | None = None, status: IncidentStatus | None = None
) -> list[IncidentSummary]:
    items = mock.incidents(as_of or mock.FRONTIER)
    return [i for i in items if status is None or i.status == status]


@router.get("/{incident_id}", response_model=IncidentDetail)
def get_incident(incident_id: str, as_of: datetime | None = None) -> IncidentDetail:
    d = mock.incident_detail(incident_id, as_of or mock.FRONTIER)
    if d is None:
        raise HTTPException(404, "incident not found at this as_of")
    return d


@router.post("/{incident_id}/acknowledge", response_model=IncidentDetail)
def acknowledge(incident_id: str, body: IncidentAction | None = None) -> IncidentDetail:
    return get_incident(incident_id)


@router.post("/{incident_id}/resolve", response_model=IncidentDetail)
def resolve(incident_id: str, body: IncidentAction | None = None) -> IncidentDetail:
    return get_incident(incident_id)
