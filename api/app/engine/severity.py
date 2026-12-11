"""Severity, SLA and titles of incidents. Severity and SLA are computed by code, never by the model.

By value and priority only, never by cause (SPEC 3):
  critical  value at stake of CRITICAL_VALUE_USD or more
  high      any P1 item (a demo or partner submission, including one that never became an MQL) or value of
            HIGH_VALUE_USD or more
  medium    everything else
Severity only ever escalates while an incident is open; the SLA hours follow it (app/sla.py).
"""

from __future__ import annotations

from app.pipeline.trace import LABELS
from app.sla import HIGH_VALUE_USD, SLA_TABLE, Sla

CRITICAL_VALUE_USD = 500_000
ORDER = {"medium": 0, "high": 1, "critical": 2}


def severity_for(value_usd: float, has_p1: bool) -> str:
    if value_usd >= CRITICAL_VALUE_USD:
        return "critical"
    if has_p1 or value_usd >= HIGH_VALUE_USD:
        return "high"
    return "medium"


def escalate(current: str | None, computed: str) -> str:
    return computed if current is None or ORDER[computed] > ORDER[current] else current


def sla_for(severity: str) -> Sla:
    return SLA_TABLE[severity]


def title_for(cause_id: str, entity_key: str, step: str, error: str | None = None) -> str:
    if cause_id == "1a":
        return f"Submissions on {entity_key} never become MQLs"
    if cause_id == "2b":
        return f"MQLs routed to {entity_key}, who left the territory"
    if cause_id == "3a":
        return f"Alerts to {entity_key} fail" + (f" with {error}" if error else "")
    reason = entity_key.split(":", 1)[1].replace("_", " ") if ":" in entity_key else None
    return f"{LABELS.get(step, step)} keeps failing" + (f": {reason}" if reason else "")


__all__ = ["CRITICAL_VALUE_USD", "HIGH_VALUE_USD", "escalate", "severity_for", "sla_for", "title_for"]
