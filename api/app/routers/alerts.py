"""OWNER: Session 3 (agent and delivery). Replace the mock with reads from alert_deliveries."""

from datetime import UTC, datetime

from fastapi import APIRouter

from app.schemas import AlertDelivery

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertDelivery])
def list_alerts(
    as_of: datetime | None = None, incident_id: str | None = None, channel: str | None = None
) -> list[AlertDelivery]:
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
