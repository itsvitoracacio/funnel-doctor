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


_SLACK_MAX_INCIDENTS = 20  # Slack allows 50 blocks per message; each incident takes one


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


def _span(delta) -> str:
    """'4 days', '1 day', '5 hours', '12 minutes'."""
    secs = max(0, int(delta.total_seconds()))
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        n = secs // size
        if n >= 1:
            return f"{n} {unit}{'' if n == 1 else 's'}"
    return "under a minute"


def _count_line(now: int, before: int | None) -> str:
    if before is None or before == now:
        return f"{now} findings"
    return f"{now} findings now, was {before}"


def followup_lines(incident: IncidentDetail, kind: AlertKind, prev: dict | None, at) -> list[str]:
    """One or two lines on what changed since the last message of this incident (SPEC 5). Never the first message
    again: no reason, no root cause, no solution."""
    before = (prev or {}).get("affected_count")
    now = incident.affected_count
    open_for = _span(at - incident.opened_at)
    if kind == "sla_breach":
        s, p = incident.sla, prev or {}
        if s.resolve_breached and not p.get("resolve_breached"):
            which, due = "resolve", s.resolve_due_at
        else:
            which, due = "acknowledge", s.ack_due_at
        hours = round((due - incident.opened_at).total_seconds() / 3600)
        return [
            f"The {hours}-hour {which} SLA passed.",
            f"Still open after {open_for}, {_count_line(now, before)}.",
        ]
    if kind == "resolved":
        lines = [f"Resolved by {incident.resolved_by or 'a person'} after {open_for}."]
        tail = f"{now} findings in all."
        if incident.monitoring_until:
            tail += f" Monitoring runs until {incident.monitoring_until:%Y-%m-%d}."
        return lines + [tail]
    if incident.resolved_at is not None:
        return [
            f"A finding arrived {_span(at - incident.resolved_at)} after the fix.",
            f"{_count_line(now, before)}.",
        ]
    return [f"Still open after {open_for}.", f"{_count_line(now, before)}."]


def compose_followup(incident: IncidentDetail, kind: AlertKind, prev: dict | None, at) -> AlertMessage:
    lines = followup_lines(incident, kind, prev, at)
    subject = f"[{incident.severity.upper()}] {_HEADLINE[kind]}: {incident.title}"
    text = " ".join(lines)
    return AlertMessage(
        subject=subject,
        slack_text=text,
        slack_blocks=[
            {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(_slack(x) for x in lines)}},
            {"type": "context", "elements": [{"type": "mrkdwn", "text": f"`{incident.incident_id}`"}]},
        ],
        email_text="\n".join([*lines, "", f"Incident {incident.incident_id}"]),
        email_html=(
            '<div style="font-family:ui-monospace,Menlo,monospace;font-size:14px;max-width:640px">'
            + "".join(f"<p>{escape(x)}</p>" for x in lines)
            + f"<p style='color:#555'>{escape(incident.incident_id)}</p></div>"
        ),
    )


def compose_batch(items: list[tuple[IncidentDetail, Diagnosis]]) -> AlertMessage:
    """One grouped alert for several incidents opened on the same tick (P2 incidents)."""
    n = len(items)
    subject = f"[MEDIUM] {n} incidents opened"
    shown = items[:_SLACK_MAX_INCIDENTS]
    blocks: list[dict] = [{"type": "header", "text": {"type": "plain_text", "text": subject}}]
    text_parts = [subject]
    html_parts = [f"<h2 style='margin:0 0 12px'>{escape(subject)}</h2>"]
    for inc, d in items:
        sla = _sla_line(inc, "opened")
        affected = f"{inc.affected_count} items, about {_usd(inc.value_at_stake_usd)} at stake"
        text_parts += [
            "",
            f"{inc.title} [{inc.severity}] ({inc.incident_id})",
            f"  Reason: {d.reason}",
            f"  Root cause: {d.root_cause}",
            f"  Probable solution: {d.probable_solution}",
            f"  Affected: {affected}",
            f"  SLA: {sla}",
        ]
        html_parts.append(
            f"<p><b>{escape(inc.title)}</b> <span style='color:#555'>[{escape(inc.severity)}] "
            f"{escape(inc.incident_id)}</span><br>{escape(d.reason)}<br><i>Root cause:</i> {escape(d.root_cause)}<br>"
            f"<i>Fix:</i> {escape(d.probable_solution)}<br><span style='color:#555'>{escape(affected)}; "
            f"{escape(sla)}</span></p>"
        )
    for inc, d in shown:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*{_slack(inc.title)}* ({inc.severity}, `{inc.incident_id}`)\n{_slack(d.reason)}\n"
                        f"_Root cause:_ {_slack(d.root_cause)}\n_Fix:_ {_slack(d.probable_solution)}\n"
                        f"{inc.affected_count} items, about {_usd(inc.value_at_stake_usd)}; "
                        f"{_slack(_sla_line(inc, 'opened'))}"
                    ),
                },
            }
        )
    if n > len(shown):
        blocks.append(
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": f"and {n - len(shown)} more in the email"}],
            }
        )
    return AlertMessage(
        subject=subject,
        slack_text=f"{subject}: " + "; ".join(i.title for i, _ in items)[:300],
        slack_blocks=blocks,
        email_text="\n".join(text_parts),
        email_html='<div style="font-family:ui-monospace,Menlo,monospace;font-size:14px;max-width:640px">'
        + "".join(html_parts)
        + "</div>",
    )
