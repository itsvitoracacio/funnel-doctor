"""Interfaces of the detection engine. Session 2 implements `Rule`s and `run_tick`; Session 3 consumes `Finding`s.

A rule is a pure function of the database and a virtual time: same data + same as_of = same findings.
That is what makes time travel a filter and the demo reproducible.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import psycopg

from app.schemas import ItemType, Lookup, Step


@dataclass
class Finding:
    item_id: str
    item_type: ItemType
    found_at: datetime  # virtual moment the failure became observable (never later than as_of)
    cause_id: str  # '1a' | '2b' | '3a' | 'generic:<step>'
    entity_key: str  # what is broken: form id, AD user id, Slack channel; defines the incident
    step: Step
    value_usd: float = 0.0
    evidence: list[Lookup] = field(default_factory=list)


class Rule(Protocol):
    id: str  # e.g. 'R-1a'
    cause_id: str
    step: Step

    def evaluate(self, conn: psycopg.Connection, as_of: datetime) -> list[Finding]:
        """Every item that has failed this rule's check as of `as_of`. Must not look at data after `as_of`."""
        ...
