"""SLA table. Severity decides how fast a human must acknowledge and fix. Hours are VIRTUAL (simulated) hours.

Severity rules (Session 2 may refine `severity_for`, but keep the table and the three names):
  critical  a stage is completely broken for a form, channel or owner (100% failure, no workaround)
  high      a stage fails for a segment, or value at stake >= HIGH_VALUE_USD
  medium    everything else, including the generic fallback
"""

from dataclasses import dataclass

HIGH_VALUE_USD = 250_000


@dataclass(frozen=True)
class Sla:
    ack_hours: int
    resolve_hours: int


SLA_TABLE: dict[str, Sla] = {
    "critical": Sla(ack_hours=4, resolve_hours=24),
    "high": Sla(ack_hours=24, resolve_hours=72),
    "medium": Sla(ack_hours=72, resolve_hours=168),
}
