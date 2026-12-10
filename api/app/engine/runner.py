"""OWNER: Session 2 (detection). Scaffold stub: Session 1's `POST /api/sim/advance` calls `run_tick` per tick.

run_tick(conn, as_of, deliver):
  1. evaluate every Rule as of `as_of`; group Findings into incidents by (cause_id, entity_key)
  2. open / update / auto-resolve incidents; write incidents, incident_findings, incident_events (virtual time = as_of)
  3. for each newly opened incident: build an EvidenceBundle, call agent.service.ensure_diagnosis, then
     delivery.service.dispatch(kind='opened', deliver=deliver); same for sla_breach and resolved
Must be idempotent: running the same tick twice changes nothing.
"""

from dataclasses import dataclass
from datetime import datetime

import psycopg


@dataclass
class TickResult:
    incidents_opened: int = 0
    incidents_resolved: int = 0
    alerts_sent: int = 0


def run_tick(conn: psycopg.Connection, as_of: datetime, *, deliver: bool = True) -> TickResult:
    return TickResult()
