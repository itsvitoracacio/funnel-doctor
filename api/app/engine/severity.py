"""Severity, SLA and titles of incidents. Severity and SLA are computed by code, never by the model.

  critical  a stage is fully broken: a form that created no MQL in the trailing 14 days, a channel where every
            delivery since the first failure failed
  high      a segment is affected (every specific cause is) or value at stake >= HIGH_VALUE_USD
  medium    everything else, including a generic incident below that value
Severity only ever escalates while an incident is open; the SLA hours follow it (app/sla.py).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.pipeline.source import OUTAGE_LOOKBACK, Snapshot
from app.pipeline.trace import LABELS
from app.sla import HIGH_VALUE_USD, SLA_TABLE, Sla

ORDER = {"medium": 0, "high": 1, "critical": 2}


def fully_broken(snap: Snapshot, cause_id: str, entity_key: str, first_found: datetime) -> bool:
    if cause_id == "1a":
        return snap.mqls_on_form_between(entity_key, snap.as_of - OUTAGE_LOOKBACK, snap.as_of) == 0
    if cause_id == "3a":
        rows = [
            n
            for n in snap.notifications.values()
            if n.channel == entity_key and n.sent_at >= first_found - timedelta(seconds=1)
        ]
        return bool(rows) and all(not n.delivered for n in rows)
    return False


def severity_for(
    snap: Snapshot, cause_id: str, entity_key: str, value_usd: float, first_found: datetime
) -> str:
    if fully_broken(snap, cause_id, entity_key, first_found):
        return "critical"
    if not cause_id.startswith("generic") or value_usd >= HIGH_VALUE_USD:
        return "high"  # every specific cause hits a segment; a generic one is high only by value at stake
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
    return f"{LABELS.get(step, step)} keeps failing: {entity_key.split(':', 1)[-1].replace('_', ' ')}"


__all__ = ["HIGH_VALUE_USD", "escalate", "severity_for", "sla_for", "title_for"]
