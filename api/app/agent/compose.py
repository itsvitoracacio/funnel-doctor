"""Deterministic alert layout. Only the diagnosis text comes from the model; everything else is computed here."""

from html import escape

from app.agent.interface import AlertKind, AlertMessage
from app.schemas import Diagnosis, IncidentDetail

_HEADLINE: dict[str, str] = {
    "opened": "Incident opened",
    "sla_breach": "SLA breached",
    "update": "Incident update",
    "resolved": "Incident resolved",
}


def _slack(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _usd(v: float) -> str:
    return f"${v:,.0f}"


def _due(dt) -> str:
    return f"{dt:%Y-%m-%d %H:%M} UTC"


def _sla_line(incident: IncidentDetail, kind: AlertKind) -> str:
    s = incident.sla
    if kind == "resolved":
        return "Resolved"
    parts = [f"acknowledge by {_due(s.ack_due_at)}" + (" (breached)" if s.ack_breached else "")]
    parts.append(f"resolve by {_due(s.resolve_due_at)}" + (" (breached)" if s.resolve_breached else ""))
    return "; ".join(parts)


def compose_alert(incident: IncidentDetail, diagnosis: Diagnosis, kind: AlertKind) -> AlertMessage:
    headline = _HEADLINE[kind]
    subject = f"[{incident.severity.upper()}] {headline}: {incident.title}"
    affected = f"{incident.affected_count} items, about {_usd(incident.value_at_stake_usd)} at stake"
    sla = _sla_line(incident, kind)
    conf = f"confidence {diagnosis.confidence:.0%}" if diagnosis.confidence is not None else "confidence n/a"
    origin = {
        "llm": "agent diagnosis",
        "cache": "agent diagnosis (cached)",
        "template": "template diagnosis",
    }[diagnosis.source]

    text_lines = [
        subject,
        "",
        f"Reason: {diagnosis.reason}",
        f"Root cause: {diagnosis.root_cause}",
        f"Probable solution: {diagnosis.probable_solution}",
        "",
        f"Affected: {affected}",
        f"SLA: {sla}",
        f"Incident {incident.incident_id} ({origin}, {conf})",
    ]
    email_text = "\n".join(text_lines)

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"{headline}: {incident.title}"[:150]}},
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Severity*\n{incident.severity}"},
                {"type": "mrkdwn", "text": f"*Step*\n{incident.step}"},
                {"type": "mrkdwn", "text": f"*Affected*\n{incident.affected_count} items"},
                {"type": "mrkdwn", "text": f"*Value at stake*\n{_usd(incident.value_at_stake_usd)}"},
            ],
        },
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Reason*\n{_slack(diagnosis.reason)}"}},
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Root cause*\n{_slack(diagnosis.root_cause)}"},
        },
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Probable solution*\n{_slack(diagnosis.probable_solution)}"},
        },
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*SLA*\n{_slack(sla)}"}},
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": f"`{incident.incident_id}` · {origin} · {conf}"}],
        },
    ]

    rows = "".join(
        f"<tr><td style='padding:2px 12px 2px 0;color:#555'>{escape(k)}</td><td>{escape(v)}</td></tr>"
        for k, v in (
            ("Severity", incident.severity),
            ("Step", incident.step),
            ("Affected", affected),
            ("SLA", sla),
        )
    )
    email_html = (
        '<div style="font-family:ui-monospace,Menlo,monospace;font-size:14px;max-width:640px">'
        f"<h2 style='margin:0 0 12px'>{escape(headline)}: {escape(incident.title)}</h2>"
        f"<table style='border-collapse:collapse;margin-bottom:12px'>{rows}</table>"
        f"<p><b>Reason</b><br>{escape(diagnosis.reason)}</p>"
        f"<p><b>Root cause</b><br>{escape(diagnosis.root_cause)}</p>"
        f"<p><b>Probable solution</b><br>{escape(diagnosis.probable_solution)}</p>"
        f"<p style='color:#555'>{escape(incident.incident_id)} · {escape(origin)} · {escape(conf)}</p></div>"
    )
    return AlertMessage(
        subject=subject,
        slack_text=f"{subject}\n{diagnosis.reason}",
        slack_blocks=blocks,
        email_text=email_text,
        email_html=email_html,
    )
