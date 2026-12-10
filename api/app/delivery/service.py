"""OWNER: Session 3. Sends an alert through every notifier and records each attempt."""

import logging
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from app.agent.interface import AlertKind, AlertMessage, get_alert_writer
from app.agent.stub import StubAlertWriter
from app.config import get_settings
from app.delivery.interface import DeliveryResult, DryRunNotifier, Notifier, get_notifiers
from app.schemas import AlertDelivery, Diagnosis, IncidentDetail

log = logging.getLogger("funnel_doctor.delivery")

_COLS = "delivery_id, incident_id, kind, channel, target, virtual_at, sent_at_real, status, error"


def _notifiers(deliver: bool) -> list[Notifier]:
    if deliver:
        return get_notifiers()  # dry_run mode inside returns DryRunNotifiers
    s = get_settings()
    return [
        DryRunNotifier("slack", s.slack_alert_channel),
        DryRunNotifier("email", s.alert_email_to or "(unset)"),
    ]


def _compose(incident: IncidentDetail, diagnosis: Diagnosis, kind: AlertKind) -> AlertMessage:
    try:
        return get_alert_writer().compose(incident, diagnosis, kind)
    except Exception:
        log.exception("alert writer failed; using the template layout")
        return StubAlertWriter().compose(incident, diagnosis, kind)


def _thread_ref(conn: psycopg.Connection, incident_id: str) -> str | None:
    row = conn.execute(
        "SELECT external_ref FROM alert_deliveries WHERE incident_id = %s AND channel = 'slack' "
        "AND status = 'sent' AND external_ref IS NOT NULL ORDER BY delivery_id LIMIT 1",
        (incident_id,),
    ).fetchone()
    return row["external_ref"] if row else None


def _already_done(
    conn: psycopg.Connection, incident_id: str, kind: str, virtual_at, channel: str, dry: bool
) -> bool:
    """One delivery per (incident, kind, virtual moment, channel): a repeated tick must not alert twice."""
    statuses = ("sent", "dry_run") if dry else ("sent",)
    return (
        conn.execute(
            "SELECT 1 FROM alert_deliveries WHERE incident_id = %s AND kind = %s AND virtual_at = %s "
            "AND channel = %s AND status = ANY(%s) LIMIT 1",
            (incident_id, kind, virtual_at, channel, list(statuses)),
        ).fetchone()
        is not None
    )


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
    message = _compose(incident, diagnosis, kind)
    dry = not deliver or get_settings().delivery_mode == "dry_run"
    thread_ref = _thread_ref(conn, incident.incident_id)
    payload = {
        "subject": message.subject,
        "slack_text": message.slack_text,
        "email_text": message.email_text,
        "thread_ref": thread_ref,
    }
    out: list[AlertDelivery] = []
    for notifier in _notifiers(deliver):
        if _already_done(conn, incident.incident_id, kind, virtual_at, notifier.channel, dry):
            continue
        try:
            result = notifier.send(
                message,
                incident_id=incident.incident_id,
                kind=kind,
                virtual_at=virtual_at,
                thread_ref=thread_ref if notifier.channel == "slack" else None,
            )
        except Exception as e:  # a notifier must not stop the others
            result = DeliveryResult(notifier.channel, "(unknown)", "failed", error=f"{type(e).__name__}: {e}")
        row = conn.execute(
            "INSERT INTO alert_deliveries (incident_id, kind, channel, target, virtual_at, status, error, payload, "
            f"external_ref) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {_COLS}",
            (
                incident.incident_id,
                kind,
                result.channel,
                result.target,
                virtual_at,
                result.status,
                result.error,
                Jsonb(payload),
                result.external_ref,
            ),
        ).fetchone()
        if result.channel == "slack" and result.status == "sent" and thread_ref is None:
            thread_ref = result.external_ref  # later notifiers in this call and later calls thread under it
        out.append(AlertDelivery(**row))
    return out


def deliveries_for(conn: psycopg.Connection, incident_id: str, as_of: datetime) -> list[AlertDelivery]:
    rows = conn.execute(
        f"SELECT {_COLS} FROM alert_deliveries WHERE incident_id = %s AND virtual_at <= %s ORDER BY delivery_id",
        (incident_id, as_of),
    ).fetchall()
    return [AlertDelivery(**r) for r in rows]
