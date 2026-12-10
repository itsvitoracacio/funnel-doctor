from datetime import UTC, datetime

import pytest

from app.agent.interface import EvidenceBundle
from app.config import get_settings
from app.schemas import Diagnosis, IncidentDetail, SlaStatus

T0 = datetime(2026, 8, 19, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    """No keys, stub agent, dry-run delivery, whatever api/.env says."""
    for k in (
        "OPENAI_API_KEY", "LANGSMITH_API_KEY", "SLACK_BOT_TOKEN", "RESEND_API_KEY", "ALERT_EMAIL_TO",
    ):  # fmt: skip
        monkeypatch.setenv(k, "")
    monkeypatch.setenv("AGENT_MODE", "stub")
    monkeypatch.setenv("DELIVERY_MODE", "dry_run")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings(monkeypatch):
    def _set(**env: str):
        for k, v in env.items():
            monkeypatch.setenv(k.upper(), v)
        get_settings.cache_clear()

    return _set


@pytest.fixture
def bundle() -> EvidenceBundle:
    return EvidenceBundle(
        incident_id="INC-3a-mql-emea", cause_id="3a", step="notified", entity_key="#mql-emea",
        as_of=T0, first_seen=T0, last_seen=T0, affected_count=3, value_at_stake_usd=100_000.0,
        sample_items=[{"item_id": "M1", "error": "channel_not_found"}], lookups=[], changelog=[],
    )  # fmt: skip


@pytest.fixture
def incident() -> IncidentDetail:
    return IncidentDetail(
        incident_id="INC-3a-mql-emea", cause_id="3a", entity_key="#mql-emea", step="notified",
        title="Alerts to #mql-emea fail with channel_not_found", severity="critical", status="open",
        opened_at=T0, affected_count=61, value_at_stake_usd=2_080_000.0,
        sla=SlaStatus(ack_due_at=T0, resolve_due_at=T0, ack_breached=False, resolve_breached=False),
    )  # fmt: skip


@pytest.fixture
def diagnosis() -> Diagnosis:
    return Diagnosis(
        reason="Alerts to <#mql-emea> fail & never arrive.", root_cause="Channel archived on 2026-08-18.",
        probable_solution="Restore the channel.", confidence=0.9, source="llm", model="m",
    )  # fmt: skip
