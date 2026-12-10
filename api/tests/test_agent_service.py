import time

from app.agent import service
from app.agent.service import ensure_diagnosis, latest_diagnosis
from app.schemas import Diagnosis
from tests.fakes import FakeConn


class CountingDiagnoser:
    def __init__(self, fail: Exception | None = None, delay: float = 0):
        self.calls, self.fail, self.delay = 0, fail, delay

    def diagnose(self, bundle):
        self.calls += 1
        time.sleep(self.delay)
        if self.fail:
            raise self.fail
        return Diagnosis(
            reason="r", root_cause="c", probable_solution="s", confidence=0.8, source="llm", model="m",
            trace_url="https://smith.example/run/1",
        )  # fmt: skip


def use(monkeypatch, d):
    monkeypatch.setattr(service, "get_diagnoser", lambda: d)


def test_cache_hit_makes_no_second_call(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    d = CountingDiagnoser()
    use(monkeypatch, d)
    conn = FakeConn()
    first = ensure_diagnosis(conn, bundle)
    second = ensure_diagnosis(
        conn, bundle.model_copy(update={"affected_count": 99})
    )  # same evidence, bigger count
    assert d.calls == 1
    assert (first.source, second.source) == ("llm", "cache")
    assert second.trace_url == first.trace_url
    assert len(conn.diagnoses) == 1


def test_changed_evidence_is_a_new_call(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    d = CountingDiagnoser()
    use(monkeypatch, d)
    conn = FakeConn()
    ensure_diagnosis(conn, bundle)
    ensure_diagnosis(conn, bundle.model_copy(update={"sample_items": [{"item_id": "M2"}]}))
    assert d.calls == 2


def test_llm_failure_falls_back_to_template_and_retries_later(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    d = CountingDiagnoser(fail=RuntimeError("openai down"))
    use(monkeypatch, d)
    conn = FakeConn()
    out = ensure_diagnosis(conn, bundle)
    assert out.source == "template"
    assert "archived" in out.root_cause  # the canned 3a text
    assert conn.diagnoses[0]["source"] == "template"
    d.fail = None  # model recovers: the stored fallback must not block a real diagnosis
    again = ensure_diagnosis(conn, bundle)
    assert again.source == "llm" and d.calls == 2
    assert conn.diagnoses[0]["source"] == "llm"


def test_timeout_falls_back_to_template(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    monkeypatch.setattr(service, "AGENT_TIMEOUT_S", 0.05)
    use(monkeypatch, CountingDiagnoser(delay=0.5))
    assert ensure_diagnosis(FakeConn(), bundle).source == "template"


def test_stub_mode_never_calls_the_model(monkeypatch, bundle):
    d = CountingDiagnoser()
    use(monkeypatch, d)
    conn = FakeConn()
    assert ensure_diagnosis(conn, bundle).source == "template"
    assert ensure_diagnosis(conn, bundle).source == "template"
    assert d.calls == 0 and len(conn.diagnoses) == 1


def test_cache_only_serves_stored_rows_and_never_calls(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    d = CountingDiagnoser()
    use(monkeypatch, d)
    conn = FakeConn()
    ensure_diagnosis(conn, bundle)
    settings(agent_mode="cache_only")
    # evidence changed, so the exact hash misses: serve the latest stored diagnosis for the incident
    out = ensure_diagnosis(conn, bundle.model_copy(update={"sample_items": []}))
    assert out.source == "cache" and d.calls == 1
    # nothing stored for this incident: template, still no call
    other = bundle.model_copy(update={"incident_id": "INC-other"})
    assert ensure_diagnosis(conn, other).source == "template" and d.calls == 1


def test_latest_diagnosis(monkeypatch, settings, bundle):
    settings(agent_mode="live")
    use(monkeypatch, CountingDiagnoser())
    conn = FakeConn()
    assert latest_diagnosis(conn, bundle.incident_id) is None
    ensure_diagnosis(conn, bundle)
    assert latest_diagnosis(conn, bundle.incident_id).reason == "r"
