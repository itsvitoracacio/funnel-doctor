from datetime import datetime

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool

from app.agent.compose import compose_alert
from app.agent.live import LiveAlertWriter, LiveDiagnoser, _Out
from app.agent.tools import build_tools
from tests.conftest import T0


class ScriptedLLM(BaseChatModel):
    """First turn asks for a tool; after the tool result there are no more calls."""

    model_name: str = "scripted"

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        if any(isinstance(m, ToolMessage) for m in messages):
            msg = AIMessage("enough")
        else:
            msg = AIMessage(
                "", tool_calls=[{"name": "notifications_log", "args": {"channel": "#mql-emea"}, "id": "c1"}]
            )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools, **kw):
        return self

    def with_structured_output(self, schema, **kw):
        def out(msgs):
            seen = [m.content for m in msgs if isinstance(m, ToolMessage)]
            return _Out(reason="r", root_cause=f"saw {seen[0]}", probable_solution="s", confidence=0.7)

        return RunnableLambda(out)


def test_graph_runs_a_tool_then_diagnoses(bundle):
    calls = []

    def notifications_log(channel: str | None = None) -> str:
        """Delivery summary."""
        calls.append(channel)
        return "channel_not_found x61"

    tool = StructuredTool.from_function(notifications_log)
    d = LiveDiagnoser(llm=ScriptedLLM(), tools_factory=lambda as_of: [tool], trace=False).diagnose(bundle)
    assert calls == ["#mql-emea"]
    assert d.source == "llm" and d.root_cause == "saw channel_not_found x61" and d.confidence == 0.7
    assert d.model == "scripted" and d.trace_url is None


def test_every_tool_query_is_clamped_to_as_of():
    seen: list[tuple[str, tuple]] = []

    class Conn:
        def execute(self, sql, params):
            seen.append((sql, params))
            return self

        def fetchall(self):
            return []

    from contextlib import contextmanager

    @contextmanager
    def factory():
        yield Conn()

    tools = build_tools(T0, factory)
    assert {t.name for t in tools} == {
        "team_member", "territory_changes", "marketing_ops_changelog", "notifications_log", "form_submissions",
    }  # fmt: skip
    args = {"team_member": {"user_id": "AD-NA-02"}}
    for t in tools:
        t.invoke(args.get(t.name, {}))
    assert len(seen) == 5
    for sql, params in seen:
        assert sql.lstrip().startswith("SELECT")
        assert T0 in params and all(not isinstance(p, datetime) or p == T0 for p in params)


def test_compose_has_blocks_escapes_and_code_computed_numbers(incident, diagnosis):
    m = compose_alert(incident, diagnosis, "opened")
    assert m.slack_blocks[0]["type"] == "header"
    blob = str(m.slack_blocks)
    assert "&lt;#mql-emea&gt;" in blob and "&amp;" in blob  # model text is escaped for mrkdwn
    assert "61 items" in m.email_text and "$2,080,000" in m.email_text
    assert "&lt;#mql-emea&gt;" in m.email_html
    assert m.subject.startswith("[CRITICAL] Incident opened")
    assert (
        LiveAlertWriter()
        .compose(incident, diagnosis, "sla_breach")
        .subject.startswith("[CRITICAL] SLA breached")
    )
