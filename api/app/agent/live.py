"""LangGraph agent: gather read-only context with a fixed toolset, then diagnose with structured output.

`LiveAlertWriter` is deterministic: the layout is code, and the only model-written text is the Diagnosis it receives.
"""

import json
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from app.agent.compose import compose_alert
from app.agent.interface import AlertKind, AlertMessage, EvidenceBundle
from app.agent.tools import build_tools
from app.agent.tracing import start_trace
from app.config import get_settings
from app.schemas import Diagnosis, IncidentDetail

MAX_TOOL_ROUNDS = 1  # one round of parallel lookups, then diagnose: two model calls, inside the 10 s budget

SYSTEM_PROMPT = """You diagnose failures in a B2B marketing-to-sales lead pipeline (form submission, MQL creation, \
routing to an account director, Slack notification, sales activity, status update).

You receive an incident: the failed step, the entity that is broken, sample failed items, lookups already made and \
nearby marketing-ops changelog entries. Produce a diagnosis a marketing-ops engineer can act on today.

Ideal diagnosis:
- reason: what is going wrong, in one or two plain sentences, naming the concrete entities (form IDs, user IDs, channel).
- root_cause: the underlying change or event that caused it, tied to evidence you saw (a changelog entry with its date, \
a team end_date, a territory change, an error string). Distinguish the cause from the symptom. If the evidence does not \
establish a cause, say what is unknown instead of guessing.
- probable_solution: the specific fix, then the cleanup of items already affected.
- confidence: 0 to 1, how well the evidence supports the root cause.

When the evidence shows something replaced by a successor (a form ID that stops while a new ID with the same name starts, \
an owner who left, a channel archived), name both identifiers and the date, and say what the downstream rule still points at.

Rules: every claim must come from the evidence or a tool result. Do not state totals, dollar values or deadlines; the \
system computes and shows those. Plain, direct language, no filler. Use the read-only tools to corroborate the likely cause \
before concluding (always check what the broken entity replaced or was replaced by, e.g. list all forms, not just the broken one), requesting every lookup you need in a single step (parallel calls); they only show data up to \
the incident time."""


class _Out(BaseModel):
    reason: str
    root_cause: str
    probable_solution: str
    confidence: float = Field(ge=0, le=1)


class _State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    rounds: int
    out: dict | None


def _default_llm() -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    s = get_settings()
    return ChatOpenAI(model=s.openai_model, api_key=s.openai_api_key, temperature=0, timeout=7, max_retries=0)


def build_graph(llm: BaseChatModel, tools: list[BaseTool]):
    with_tools = llm.bind_tools(tools)
    structured = llm.with_structured_output(_Out)

    def gather(state: _State) -> dict:
        return {"messages": [with_tools.invoke(state["messages"])]}

    def after_gather(state: _State) -> str:
        return "tools" if getattr(state["messages"][-1], "tool_calls", None) else "diagnose"

    tool_node = ToolNode(tools)

    def run_tools(state: _State) -> dict:
        return {**tool_node.invoke({"messages": state["messages"]}), "rounds": state["rounds"] + 1}

    def after_tools(state: _State) -> str:
        return "diagnose" if state["rounds"] >= MAX_TOOL_ROUNDS else "gather"

    def diagnose(state: _State) -> dict:
        msgs = [*state["messages"], HumanMessage("Now give the final diagnosis.")]
        out = structured.invoke(msgs)
        return {"out": out.model_dump() if isinstance(out, BaseModel) else dict(out)}

    g = StateGraph(_State)
    g.add_node("gather", gather)
    g.add_node("tools", run_tools)
    g.add_node("diagnose", diagnose)
    g.set_entry_point("gather")
    g.add_conditional_edges("gather", after_gather, {"tools": "tools", "diagnose": "diagnose"})
    g.add_conditional_edges("tools", after_tools, {"gather": "gather", "diagnose": "diagnose"})
    g.add_edge("diagnose", END)
    return g.compile()


def _bundle_message(b: EvidenceBundle) -> str:
    payload = b.model_dump(mode="json", exclude={"affected_count", "value_at_stake_usd"})
    return "Incident evidence (JSON):\n" + json.dumps(payload, indent=1, default=str)


class LiveDiagnoser:
    def __init__(
        self,
        llm: BaseChatModel | None = None,
        tools_factory: Callable[[Any], list[BaseTool]] | None = None,
        trace: bool = True,
    ):
        self._llm = llm
        self._tools_factory = tools_factory or build_tools
        self._trace = trace

    def diagnose(self, bundle: EvidenceBundle) -> Diagnosis:
        llm = self._llm or _default_llm()
        graph = build_graph(llm, self._tools_factory(bundle.as_of))
        env = get_settings().app_env
        trace = start_trace() if self._trace else None
        config: dict[str, Any] = {
            "run_name": "funnel-doctor-diagnose",
            "tags": [f"incident_id:{bundle.incident_id}", f"cause_id:{bundle.cause_id}", f"env:{env}"],
            "metadata": {"incident_id": bundle.incident_id, "cause_id": bundle.cause_id, "env": env},
        }
        if trace:
            config["callbacks"] = [trace.tracer]
        state = graph.invoke(
            {
                "messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(_bundle_message(bundle))],
                "rounds": 0,
                "out": None,
            },
            config=config,
        )
        out = _Out(**state["out"])
        return Diagnosis(
            reason=out.reason,
            root_cause=out.root_cause,
            probable_solution=out.probable_solution,
            confidence=out.confidence,
            source="llm",
            model=getattr(llm, "model_name", None) or get_settings().openai_model,
            trace_url=trace.url() if trace else None,
        )


class LiveAlertWriter:
    def compose(self, incident: IncidentDetail, diagnosis: Diagnosis, kind: AlertKind) -> AlertMessage:
        return compose_alert(incident, diagnosis, kind)
