"""Detection rules R-1a, R-2b, R-3a and the generic fallback (SPEC section 3).

Each rule is a pure function of the database and `as_of`. The decision for every input lives in
`app/pipeline/trace.py`; a rule turns the inputs it claims into `Finding`s with their evidence lookups, so the
event list, the event detail and the incidents can never disagree.
"""

from __future__ import annotations

from datetime import datetime

import psycopg

from app.constants import VALUE_PER_LEAD_USD
from app.engine.types import Finding
from app.pipeline.source import Snapshot, load_snapshot
from app.pipeline.trace import ItemTrace, describe_steps, trace_all

VALUE_TIERS = ("A", "B", "C")
SYSTEM_STEPS = (
    "capture",
    "mql_created",
    "routed",
    "notified",
)  # steps whose failure can open a generic incident


def value_for(t: ItemTrace) -> float:
    """$34,166 per finding on a tier A, B or C account; $0 for tier D, not scored or no account."""
    return float(VALUE_PER_LEAD_USD) if t.item.fit_tier in VALUE_TIERS else 0.0


def _finding(snap: Snapshot, t: ItemTrace, step: str, cause_id: str, entity_key: str) -> Finding:
    s = t.step(step)
    detail = next(d for d in describe_steps(snap, t) if d.step == step)
    return Finding(
        item_id=t.item.item_id,
        item_type=t.item.item_type,
        found_at=s.found_at,
        cause_id=cause_id,
        entity_key=entity_key,
        step=step,
        value_usd=value_for(t),
        evidence=detail.lookups,
    )


class _SpecificRule:
    id: str
    cause_id: str
    step: str

    def evaluate(
        self, conn: psycopg.Connection, as_of: datetime, *, snapshot: Snapshot | None = None
    ) -> list[Finding]:
        snap = snapshot or load_snapshot(conn, as_of)
        out = []
        for t in trace_all(snap).values():
            s = t.step(self.step)
            if s.status == "failed" and s.cause_id == self.cause_id:
                out.append(_finding(snap, t, self.step, self.cause_id, s.entity or ""))
        return sorted(out, key=lambda f: (f.found_at, f.item_id))


class R1a(_SpecificRule):
    """A submission with no MQL on a form that created no MQL in the trailing 14 days and has 3+ unmatched
    submissions (a form outage). found_at = submission time + 15 min. Entity = form_id."""

    id, cause_id, step = "R-1a", "1a", "mql_created"


class R2b(_SpecificRule):
    """An MQL assigned to the old_ad of a territory change whose effective_date is on or before the MQL date.
    Evidence carries team.end_date of that AD. found_at = assigned_at. Entity = the old AD's user_id."""

    id, cause_id, step = "R-2b", "2b", "routed"


class R3a(_SpecificRule):
    """A notifications_log row with delivered = false. found_at = sent_at. Entity = the Slack channel."""

    id, cause_id, step = "R-3a", "3a", "notified"


class Generic:
    """Any input with a failed step that no specific rule claimed: one finding at its first failed step.
    Only system steps count (capture, mql_created, routed, notified); sales_activity and status_updated never do.
    Entity = 'routed:<reason>' for routing, the step alone for the others (not the form). The runner decides when a group of these becomes an incident (15+ in 28 days)."""

    id = "R-generic"
    cause_id = "generic"
    step = "any"

    def evaluate(
        self, conn: psycopg.Connection, as_of: datetime, *, snapshot: Snapshot | None = None
    ) -> list[Finding]:
        snap = snapshot or load_snapshot(conn, as_of)
        out = []
        for t in trace_all(snap).values():
            if t.verdict != "failed" or t.failed_causes & {"1a", "2b", "3a"}:
                continue
            first = t.failed[0]
            if first.step not in SYSTEM_STEPS:
                # Sales activity and status update are about people, not the system: the input stays `unworked`
                # in Monitor and in the counts, but never opens or joins a generic incident.
                continue
            out.append(
                _finding(snap, t, first.step, first.cause_id, generic_entity(t, first.step, first.code))
            )
        return sorted(out, key=lambda f: (f.found_at, f.item_id))


def generic_entity(t: ItemTrace, step: str, code: str) -> str:
    if step == "routed":
        return f"routed:{'unassigned_queue' if code == 'sys_queue' else 'owner_inactive' if code == 'owner_inactive' else 'no_routing_row'}"
    return step


RULES = (R1a(), R2b(), R3a(), Generic())


def evaluate_all(
    conn: psycopg.Connection, as_of: datetime, snapshot: Snapshot | None = None
) -> list[Finding]:
    snap = snapshot or load_snapshot(conn, as_of)
    out: list[Finding] = []
    for rule in RULES:
        out.extend(rule.evaluate(conn, as_of, snapshot=snap))
    return out
