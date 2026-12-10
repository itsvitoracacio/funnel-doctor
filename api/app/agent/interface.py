"""Agent interface. Session 3 implements it with LangGraph + LangChain (OpenAI) and traces every call to LangSmith.

Session 2 (detection) calls only `get_diagnoser()` and `get_alert_writer()`; it never imports LangChain.
"""

from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.config import get_settings
from app.schemas import Diagnosis, IncidentDetail, Lookup, Step


class EvidenceBundle(BaseModel):
    """Everything the agent may look at. Built by the detection engine, read-only, deterministic."""

    incident_id: str
    cause_id: str
    step: Step
    entity_key: str
    as_of: datetime
    first_seen: datetime
    last_seen: datetime
    affected_count: int
    value_at_stake_usd: float
    sample_items: list[dict[str, Any]]
    lookups: list[Lookup]
    changelog: list[dict[str, Any]] = []  # marketing_ops_changelog entries near first_seen


class AlertMessage(BaseModel):
    subject: str
    slack_text: str  # fallback text
    slack_blocks: list[dict[str, Any]]
    email_text: str
    email_html: str


AlertKind = Literal["opened", "sla_breach", "update", "resolved"]


class Diagnoser(Protocol):
    def diagnose(self, bundle: EvidenceBundle) -> Diagnosis: ...


class AlertWriter(Protocol):
    def compose(self, incident: IncidentDetail, diagnosis: Diagnosis, kind: AlertKind) -> AlertMessage: ...


def get_diagnoser() -> Diagnoser:
    from app.agent.stub import StubDiagnoser

    if get_settings().agent_mode == "stub":
        return StubDiagnoser()
    from app.agent.live import LiveDiagnoser  # Session 3 creates this module

    return LiveDiagnoser()


def get_alert_writer() -> AlertWriter:
    from app.agent.stub import StubAlertWriter

    if get_settings().agent_mode == "stub":
        return StubAlertWriter()
    from app.agent.live import LiveAlertWriter  # Session 3 creates this module

    return LiveAlertWriter()
