"""OWNER: Session 3. Sends an alert through every notifier and records each attempt."""

import logging
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from app.agent.compose import compose_batch, compose_followup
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


def _previous_message(conn: psycopg.Connection, incident_id: str) -> dict | None:
    """The payload of the incident's last message: what a follow-up compares against."""
    row = conn.execute(
        "SELECT payload FROM alert_deliveries WHERE incident_id = %s AND channel = 'slack' "
        "AND status IN ('sent','dry_run') ORDER BY delivery_id DESC LIMIT 1",
        (incident_id,),
    ).fetchone()
    return row["payload"] if row else None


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


def _send(notifier: Notifier, message: AlertMessage, kind: str, virtual_at: datetime, thread_ref: str | None):
    try:
        return notifier.send(
            message, incident_id=None, kind=kind, virtual_at=virtual_at, thread_ref=thread_ref
        )
    except Exception as e:  # a notifier must not stop the others
        return DeliveryResult(notifier.channel, "(unknown)", "failed", error=f"{type(e).__name__}: {e}")


def _record(conn, incident_id: str, kind: str, result: DeliveryResult, virtual_at, payload: dict) -> dict:
    return conn.execute(
        "INSERT INTO alert_deliveries (incident_id, kind, channel, target, virtual_at, status, error, payload, "
        f"external_ref) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {_COLS}",
        (
            incident_id,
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
    thread_ref = _thread_ref(conn, incident.incident_id)
    prev = _previous_message(conn, incident.incident_id)
    if kind == "opened" or prev is None:
        message = _compose(
            incident, diagnosis, kind
        )  # the first message of an incident carries the full layout
    else:  # a follow-up says only what changed, and never repeats the first message
        message = compose_followup(incident, kind, prev, virtual_at)
    dry = not deliver or get_settings().delivery_mode == "dry_run"
    payload = {
        "affected_count": incident.affected_count,
        "ack_breached": incident.sla.ack_breached,
        "resolve_breached": incident.sla.resolve_breached,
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
        row = _record(conn, incident.incident_id, kind, result, virtual_at, payload)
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


def dispatch_batch(
    conn: psycopg.Connection,
    items: list[tuple[IncidentDetail, Diagnosis]],
    virtual_at: datetime,
    deliver: bool = True,
) -> list[AlertDelivery]:
    """One grouped `opened` alert for the incidents in `items` (P2 incidents opened on the same tick).

    Sends one Slack message and one email listing every incident, and writes one `alert_deliveries` row per
    incident and channel, all sharing the same message reference. Later follow-ups for each incident thread under
    that message. An incident already delivered for this moment on a channel is left out of that channel's
    message; a repeat call for the same moment returns []. A single item is sent with `dispatch`.
    """
    if not items:
        return []
    if len(items) == 1:
        inc, d = items[0]
        return dispatch(conn, inc, d, "opened", virtual_at, deliver=deliver)
    dry = not deliver or get_settings().delivery_mode == "dry_run"
    out: list[AlertDelivery] = []
    for notifier in _notifiers(deliver):
        pending = [
            (i, d)
            for i, d in items
            if not _already_done(conn, i.incident_id, "opened", virtual_at, notifier.channel, dry)
        ]
        if not pending:
            continue
        try:
            message = compose_batch(pending)
        except Exception:
            log.exception("batch layout failed; sending one alert per incident")
            for i, d in pending:
                out += dispatch(conn, i, d, "opened", virtual_at, deliver=deliver)
            return out
        result = _send(notifier, message, "opened", virtual_at, None)
        payload = {
            "subject": message.subject,
            "slack_text": message.slack_text,
            "email_text": message.email_text,
            "batch": [i.incident_id for i, _ in pending],
        }
        for i, _ in pending:
            mine = {
                **payload,
                "affected_count": i.affected_count,
                "ack_breached": i.sla.ack_breached,
                "resolve_breached": i.sla.resolve_breached,
            }
            out.append(AlertDelivery(**_record(conn, i.incident_id, "opened", result, virtual_at, mine)))
    return out
