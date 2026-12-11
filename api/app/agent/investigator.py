"""The investigator: from a scoped cut to a `Proposal` (SPEC 12, steps 3 and 4).

A LangGraph graph states hypotheses for one cut, verifies them with read-only lookups limited to data up to
`as_of`, and picks a catalog template with its parameters. Code, not the model, then runs the backtest and checks the
choice against the data: a check that does not cover the cut is dropped. The model never touches a number the
system computes.

Modes (`AGENT_MODE`): `live` calls the model, with a 12 s cutoff per cut; a failure or timeout falls back to an
unscoped proposal that proposes nothing. `stub` and `cache_only` never call a model: a deterministic matcher picks
the catalog template that best covers the cut. Every live call is traced with tags `proposal`, `incident_id`, `env`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from app.agent.tools import build_tools
from app.agent.tracing import start_trace
from app.config import get_settings
from app.learning.cuts import ScopedCut
from app.schemas import Backtest, Check, Cut, Hypothesis, Lookup, Proposal, ProposalPart

INVESTIGATE_TIMEOUT_S = 12
MAX_TOOL_ROUNDS = 1
MIN_COVERAGE = 0.8  # a check must flag at least this share of the cut's unexplained inputs
MAX_WORKERS = 4
SAMPLE_ROWS = 3

SYSTEM_PROMPT = """You investigate one slice of leads that salespeople never worked, in a B2B marketing-to-sales \
pipeline (form submission, MQL, routing to an account director, Slack notification, sales activity, status update). \
A deterministic search found that slice: a cut of one or two feature conditions that holds almost only unworked leads.

Ideal outcome: decide whether the slice is a failure someone can prevent, and if so, which check from the catalog \
would have flagged it.

- hypotheses: two or three, each one sentence on why this slice goes unworked, with a verdict (supported, refuted or \
inconclusive) and the evidence in one short sentence citing the lookups you ran. A slice that is simply leads sales \
ignores by policy (low fit, existing customers) is not a failure: say so, and mark its hypotheses refuted or inconclusive.
- template_id and params_json: the catalog template that would have flagged the slice, with parameter values \
as a JSON object. The backtest table shows each check's coverage; use try_check to test other parameters; it reports how many inputs \
the check flags inside and outside the slice. Leave template_id empty when no template fits. Leave parameters empty unless the backtest shows false positives that a parameter would remove; never restrict a check to a value you saw in only a few sample rows.
- check_name: a short name for the check.
- prevention: one sentence on what the check watches for.
- fix_description (one sentence) and fix_request_text (under 60 words): the fix someone outside the system must make, \
and the message to send to the owning team (what is broken, what to change, how many leads are affected: use the \
number given).

Be brief everywhere: the answer has a 12 second budget.

Rules: every claim comes from the slice, the lookups or the catalog. Do not invent identifiers. Do not state dollar \
values or deadlines. Request every lookup you need in one step (parallel calls); lookups show data up to the \
investigation time only. Plain, direct language."""


class _Hyp(BaseModel):
    statement: str
    verdict: Literal["supported", "refuted", "inconclusive"]
    evidence: str = Field(description="what the lookups showed")
    tools_used: list[str] = Field(default=[], description="names of the lookups this verdict rests on")


class _Plan(BaseModel):
    hypotheses: list[_Hyp]
    template_id: str = Field(description="catalog template id, or empty when none fits")
    params_json: str = Field(description="JSON object of template parameters, '{}' if none")
    check_name: str
    prevention: str
    fix_description: str
    fix_request_text: str


class _State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    rounds: int
    out: dict | None


# ------------------------------------------------------------------ catalog access
def _catalog(catalog: Any | None = None) -> dict[str, Any]:
    """`TEMPLATES` of S2's `app.learning.catalog` (see docs/requests/s3-to-s2-catalog.md), or an injected mapping."""
    if catalog is not None:
        return dict(getattr(catalog, "TEMPLATES", catalog))
    from app.learning import catalog as mod  # noqa: PLC0415 - owned by S2; absent until merged

    return dict(mod.TEMPLATES)


def _defaults(t: Any) -> dict[str, Any]:
    return dict(getattr(t, "default_params", None) or {})


def _catalog_text(templates: dict[str, Any]) -> str:
    return json.dumps(
        [
            {"template_id": tid, "name": t.name, "description": t.description, "params": t.params}
            for tid, t in sorted(templates.items())
        ],
        separators=(",", ":"),
    )


def _evaluate(t: Any, snapshot, params: dict[str, Any]) -> dict[str, str]:
    return dict(t.evaluate(snapshot, params))


def cut_key(cut: Cut) -> str:
    """Stable id of a cut's conditions, so the caller investigates each distinct cut once."""
    return "&".join(sorted(f"{c.dimension}={c.value}" for c in cut.conditions))


# ------------------------------------------------------------------ the cut as the model sees it
def _profile(rows_by_id: dict[str, dict], ids: list[str]) -> dict[str, Any]:
    """What the slice has in common (columns where one value holds for 90% or more of it) and a few sample rows."""
    rows = [rows_by_id[i] for i in ids if i in rows_by_id]
    common: dict[str, dict[str, float]] = {}
    for k in rows[0] if rows else []:
        if k in ("item_id", "ts", "outcome", "judged", "unworked", "unexplained"):
            continue
        counts: dict[str, int] = {}
        for r in rows:
            counts[str(r.get(k))] = counts.get(str(r.get(k)), 0) + 1
        v, n = max(counts.items(), key=lambda kv: kv[1])
        if n / len(rows) >= 0.9:
            common[k] = {"value": v, "share": round(n / len(rows), 2)}  # type: ignore[dict-item]
    sample = [
        {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in r.items() if v is not None}
        for r in rows[:SAMPLE_ROWS]
    ]
    return {"common_to_the_slice": common, "sample_inputs": sample}


def _coverage(
    templates: dict[str, Any], snapshot, rows: list[dict], scoped: ScopedCut
) -> list[dict[str, Any]]:
    """Each catalog check run with its default parameters: how many inputs it flags inside the slice, and outside it
    among the unworked and among the worked. Only checks that flag something in the slice are listed."""
    ids = set(scoped.item_ids)
    unworked = {r["item_id"] for r in rows if r["unworked"] and r["judged"]}
    worked = {r["item_id"] for r in rows if r["outcome"] == "worked"}
    out = []
    for tid, t in sorted(templates.items()):
        try:
            flagged = set(_evaluate(t, snapshot, _defaults(t)))
        except Exception:
            continue
        if flagged & ids:
            out.append(
                {
                    "template_id": tid,
                    "flags_inside_slice": len(flagged & ids),
                    "slice_size": len(ids),
                    "flags_outside_slice_unworked": len(flagged & unworked - ids),
                    "flags_outside_slice_worked": len(flagged & worked),
                }
            )
    return out


def _cut_message(
    scoped: ScopedCut,
    rows_by_id: dict[str, dict],
    templates: dict[str, Any],
    as_of: datetime,
    coverage: list[dict],
) -> str:
    c = scoped.cut
    payload = {
        "investigation_time": as_of.isoformat(),
        "slice": {
            "conditions": [f"{x.dimension} = {x.value}" for x in c.conditions],
            "unworked_inputs": c.support,
            "inputs_in_slice_since_start": c.total,
            "purity": c.purity,
            "first_unworked_at": c.starts_at.isoformat() if c.starts_at else None,
            "pure_cuts_found_by_chance_when_labels_are_shuffled": c.chance_matches,
        },
        "other_cuts_in_the_same_search": [
            [f"{x.dimension} = {x.value}" for x in a.conditions] for a in scoped.alternatives
        ],
        **_profile(rows_by_id, scoped.item_ids),
    }
    return (
        "Slice (JSON):\n"
        + json.dumps(payload, default=str, separators=(",", ":"))
        + "\n\nCatalog of checks (JSON):\n"
        + _catalog_text(templates)
        + "\n\nBacktest of every check with default parameters over the data so far (JSON; checks that flag nothing "
        + "in the slice are left out):\n"
        + json.dumps(coverage, separators=(",", ":"))
    )


# ------------------------------------------------------------------ tools
def _investigation_tools(
    snapshot, rows: list[dict], scoped: ScopedCut, templates: dict[str, Any], as_of: datetime, conn_factory
) -> list[BaseTool]:
    ids = set(scoped.item_ids)
    unworked = {r["item_id"] for r in rows if r["unworked"] and r["judged"]}
    worked = {r["item_id"] for r in rows if r["outcome"] == "worked"}

    def try_check(template_id: str, params_json: str = "{}") -> str:
        """Run one catalog check over the data and report how many inputs it flags: inside the slice, outside it and
        unworked, outside it and worked. Use it to test a template and its parameters before choosing."""
        t = templates.get(template_id)
        if t is None:
            return json.dumps({"error": f"unknown template_id {template_id!r}", "known": sorted(templates)})
        try:
            params = json.loads(params_json or "{}")
            params = {k: v for k, v in params.items() if v not in ("", None)}  # empty means unrestricted
            bad = sorted(set(params) - set(t.params))
            if bad:
                return json.dumps({"error": f"unknown params {bad}", "declared": t.params})
            flagged = set(_evaluate(t, snapshot, {**_defaults(t), **params}))
        except Exception as e:  # a model-written call must never crash the graph
            return json.dumps({"error": str(e)[:200]})
        return json.dumps(
            {
                "flagged": len(flagged),
                "flagged_inside_slice": len(flagged & ids),
                "slice_size": len(ids),
                "flagged_outside_slice_unworked": len(flagged & unworked - ids),
                "flagged_outside_slice_worked": len(flagged & worked),
            }
        )

    extra = StructuredTool.from_function(try_check, name="try_check")
    return [*build_tools(as_of, conn_factory), extra]


# ------------------------------------------------------------------ graph
def build_graph(llm: BaseChatModel, tools: list[BaseTool]):
    with_tools = llm.bind_tools(tools)
    structured = llm.with_structured_output(_Plan)
    tool_node = ToolNode(tools)

    def gather(state: _State) -> dict:
        return {"messages": [with_tools.invoke(state["messages"])]}

    def after_gather(state: _State) -> str:
        return "tools" if getattr(state["messages"][-1], "tool_calls", None) else "conclude"

    def run_tools(state: _State) -> dict:
        return {**tool_node.invoke({"messages": state["messages"]}), "rounds": state["rounds"] + 1}

    def after_tools(state: _State) -> str:
        return "conclude" if state["rounds"] >= MAX_TOOL_ROUNDS else "gather"

    def conclude(state: _State) -> dict:
        out = structured.invoke([*state["messages"], HumanMessage("Now give the final plan.")])
        return {"out": out.model_dump() if isinstance(out, BaseModel) else dict(out)}

    g = StateGraph(_State)
    g.add_node("gather", gather)
    g.add_node("tools", run_tools)
    g.add_node("conclude", conclude)
    g.set_entry_point("gather")
    g.add_conditional_edges("gather", after_gather, {"tools": "tools", "conclude": "conclude"})
    g.add_conditional_edges("tools", after_tools, {"gather": "gather", "conclude": "conclude"})
    g.add_edge("conclude", END)
    return g.compile()


def _lookups(messages: list[AnyMessage]) -> dict[str, list[Lookup]]:
    """The tool calls of the run as `Lookup`s, by tool name."""
    calls = {}
    for m in messages:
        for c in getattr(m, "tool_calls", None) or []:
            calls[c["id"]] = c
    out: dict[str, list[Lookup]] = {}
    for m in messages:
        if isinstance(m, ToolMessage) and m.tool_call_id in calls:
            c = calls[m.tool_call_id]
            try:
                result = json.loads(m.content) if isinstance(m.content, str) else m.content
            except ValueError:
                result = m.content
            args = ", ".join(f"{k}={v!r}" for k, v in c["args"].items() if v not in (None, ""))
            out.setdefault(c["name"], []).append(
                Lookup(
                    name=c["name"],
                    source_table=_TABLES.get(c["name"], "catalog"),
                    query=f"{c['name']}({args})",
                    result=result,
                )
            )
    return out


_TABLES = {
    "team_member": "team",
    "territory_changes": "territory_changes",
    "marketing_ops_changelog": "marketing_ops_changelog",
    "notifications_log": "notifications_log",
    "form_submissions": "form_submissions",
    "try_check": "catalog",
}


# ------------------------------------------------------------------ proposal assembly (deterministic)
def _backtest(flagged: dict[str, str], rows: list[dict], snapshot, as_of: datetime) -> Backtest:
    from app.pipeline.trace import trace_all  # noqa: PLC0415 - same as cuts.py

    traces = trace_all(snapshot)
    caught_ids = [r["item_id"] for r in rows if r["item_id"] in flagged and r["unworked"] and r["judged"]]
    fps = sum(1 for r in rows if r["item_id"] in flagged and r["outcome"] == "worked")
    leads = []
    for i in caught_ids:
        t = traces[i]
        if t.window_end is not None:
            leads.append((t.window_end - t.item.ts).total_seconds() / 3600)
    return Backtest(
        as_of=as_of,
        caught=len(caught_ids),
        false_positives=fps,
        earliest_catch_lead_hours=round(sum(leads) / len(leads), 1) if leads else None,
    )


def _assemble(
    n: int,
    scoped: ScopedCut,
    as_of: datetime,
    hypotheses: list[Hypothesis],
    template_id: str | None,
    params: dict[str, Any],
    names: dict[str, str],
    templates: dict[str, Any],
    snapshot,
    rows: list[dict],
    trace_url: str | None,
) -> Proposal | None:
    """Check the model's choice against the data and build the draft. A choice the data does not back: None."""
    cut = scoped.cut
    check = backtest = prevention = None
    if template_id in templates:
        t = templates[template_id]
        flagged = _evaluate(t, snapshot, {**_defaults(t), **params})
        inside = len(set(flagged) & set(scoped.item_ids))
        if params and (not scoped.item_ids or inside / len(scoped.item_ids) < MIN_COVERAGE):
            params = {}  # the model narrowed the check too far (e.g. to one form seen in a sample row): try it unrestricted
            flagged = _evaluate(t, snapshot, _defaults(t))
            inside = len(set(flagged) & set(scoped.item_ids))
        if scoped.item_ids and inside / len(scoped.item_ids) >= MIN_COVERAGE:
            backtest = _backtest(flagged, rows, snapshot, as_of)
            check = Check(
                check_id=f"CHK-DRAFT-{n}",
                name=names.get("check_name") or t.name,
                template=template_id,
                params={**_defaults(t), **params},
                status="proposed",
                fired_count=len(flagged),
            )
            prevention = ProposalPart(
                description=names.get("prevention") or t.description,
                owner="internal",
                status="proposed",
                affected_rows=len(flagged),
            )
    if check is None:
        return None  # no catalog check covers this slice: nothing to prevent, so nothing to propose
    fix = ProposalPart(
        description=names.get("fix_description")
        or "Fix the cause upstream, then clean up the affected inputs.",
        owner="external",
        status="proposed",
        request_text=names.get("fix_request_text"),
        affected_rows=cut.support,
    )
    return Proposal(
        proposal_id=f"PRP-DRAFT-{n}",
        created_at=as_of,
        scoped=True,
        scope=cut,
        alternatives=scoped.alternatives,
        hypotheses=hypotheses,
        check=check,
        backtest=backtest,
        prevention=prevention,
        fix=fix,
        status="proposed",
        trace_url=trace_url,
    )


def unscoped_proposal(
    n: int, cut: Cut | None, as_of: datetime, alternatives: list[Cut] | None = None
) -> Proposal:
    """Nothing could be scoped (or the model failed): a person takes over, carrying the best partial cut."""
    return Proposal(
        proposal_id=f"PRP-DRAFT-{n}",
        created_at=as_of,
        scoped=False,
        scope=cut,
        alternatives=alternatives or [],
        status="proposed",
    )


# ------------------------------------------------------------------ the two investigators
class StubInvestigator:
    """No model: the catalog template whose backtest covers the cut best, with its default parameters."""

    def investigate(self, n, scoped, rows, snapshot, templates, as_of) -> Proposal | None:
        ids = set(scoped.item_ids)
        worked = {r["item_id"] for r in rows if r["outcome"] == "worked"}
        best = None
        for tid, t in sorted(templates.items()):
            flagged = set(_evaluate(t, snapshot, _defaults(t)))
            cover = len(flagged & ids) / len(ids) if ids else 0.0
            if cover < MIN_COVERAGE:
                continue
            key = (len(flagged & worked), -cover, len(flagged))  # fewest false positives, then widest cover
            if best is None or key < best[0]:
                best = (key, tid, t)
        if best is None:
            return None
        _, tid, t = best
        c = scoped.cut
        where = " and ".join(f"{x.dimension} = {x.value}" for x in c.conditions)
        hyp = Hypothesis(
            statement=f"{t.name} explains the unworked inputs where {where}.",
            verdict="supported",
            evidence=[],
        )
        request = (
            f"{c.support} leads where {where} went unworked since {c.starts_at:%Y-%m-%d}. "
            f"The check '{t.name}' flags them. Please find what is broken for this slice and fix it."
        )
        return _assemble(
            n,
            scoped,
            as_of,
            [hyp],
            tid,
            {},
            {"check_name": t.name, "prevention": t.description, "fix_request_text": request},
            templates,
            snapshot,
            rows,
            None,
        )


def _default_llm() -> BaseChatModel:
    from langchain_openai import ChatOpenAI  # noqa: PLC0415

    s = get_settings()
    return ChatOpenAI(
        model=s.openai_model,
        api_key=s.openai_api_key,
        temperature=0,
        timeout=8,
        max_retries=0,
        max_tokens=900,
    )


class LiveInvestigator:
    def __init__(
        self, llm: BaseChatModel | None = None, trace: bool = True, conn_factory: Callable | None = None
    ):
        self._llm = llm
        self._trace = trace
        self._conn_factory = conn_factory

    def investigate(self, n, scoped, rows, snapshot, templates, as_of, incident_id=None) -> Proposal | None:
        from app.db import connection  # noqa: PLC0415

        rows_by_id = {r["item_id"]: r for r in rows}
        llm = self._llm or _default_llm()
        tools = _investigation_tools(
            snapshot, rows, scoped, templates, as_of, self._conn_factory or connection
        )
        graph = build_graph(llm, tools)
        env = get_settings().app_env
        iid = incident_id or "unassigned"
        trace = start_trace() if self._trace else None
        config: dict[str, Any] = {
            "run_name": "funnel-doctor-investigate",
            "tags": ["proposal", f"incident_id:{iid}", f"env:{env}"],
            "metadata": {"incident_id": iid, "env": env, "cut": cut_key(scoped.cut)},
        }
        if trace:
            config["callbacks"] = [trace.tracer]
        state = graph.invoke(
            {
                "messages": [
                    SystemMessage(SYSTEM_PROMPT),
                    HumanMessage(
                        _cut_message(
                            scoped, rows_by_id, templates, as_of, _coverage(templates, snapshot, rows, scoped)
                        )
                    ),
                ],
                "rounds": 0,
                "out": None,
            },
            config=config,
        )
        plan = _Plan(**state["out"])
        looked = _lookups(state["messages"])
        hyps = [
            Hypothesis(
                statement=h.statement,
                verdict=h.verdict,
                evidence=[lk for name in h.tools_used for lk in looked.get(name, [])][:6]
                + [Lookup(name="finding", source_table="agent", query="evidence summary", result=h.evidence)],
            )
            for h in plan.hypotheses
        ]
        if not any(h.verdict == "supported" for h in hyps):
            return None
        try:
            params = json.loads(plan.params_json or "{}")
            params = params if isinstance(params, dict) else {}
        except ValueError:
            params = {}
        t = templates.get(plan.template_id)
        if t is not None:
            params = {k: v for k, v in params.items() if k in t.params and v not in ("", None)}
        return _assemble(
            n,
            scoped,
            as_of,
            hyps,
            plan.template_id or None,
            params,
            {
                "check_name": plan.check_name,
                "prevention": plan.prevention,
                "fix_description": plan.fix_description,
                "fix_request_text": plan.fix_request_text,
            },
            templates,
            snapshot,
            rows,
            trace.url() if trace else None,
        )


# ------------------------------------------------------------------ entry points
def _run_one(n, scoped, rows, snapshot, templates, as_of, incident_id, conn_factory=None) -> Proposal | None:
    mode = get_settings().agent_mode
    if mode != "live":
        return StubInvestigator().investigate(n, scoped, rows, snapshot, templates, as_of)
    ex = ThreadPoolExecutor(max_workers=1)
    try:
        fut = ex.submit(
            LiveInvestigator().investigate, n, scoped, rows, snapshot, templates, as_of, incident_id
        )
        return fut.result(timeout=INVESTIGATE_TIMEOUT_S)
    except Exception:  # timeout, model error, bad output: propose nothing and hand the slice to a person
        return unscoped_proposal(n, scoped.cut, as_of, scoped.alternatives)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


@contextmanager
def _same(conn):
    yield conn


def investigate(
    conn,
    snapshot,
    cut_result,
    as_of: datetime,
    *,
    rows: list[dict] | None = None,
    catalog: Any | None = None,
    incident_id: str | None = None,
    first_number: int = 1,
) -> list[Proposal]:
    """One draft `Proposal` per scoped cut that holds up; `[]` when none does.

    - A cut whose hypotheses are not supported (leads sales ignores by policy) yields no proposal.
    - No scoped cut but a best partial one yields one unscoped proposal (`scoped=False`, no check).
    - Ids are drafts (`PRP-DRAFT-n`, `CHK-DRAFT-n`); S2 assigns the real ones and `incident_id`.
    `rows` is the feature table (built from `snapshot` when omitted; pass the same one used for the search).
    """
    from app.learning.cuts import build_feature_table  # noqa: PLC0415

    rows = rows if rows is not None else build_feature_table(snapshot)
    if not cut_result.cuts:
        if cut_result.best_partial is not None:
            return [unscoped_proposal(first_number, cut_result.best_partial, as_of)]
        return []
    templates = _catalog(catalog)
    # The model's lookups run on the caller's connection (read-only, clamped to as_of); the pool when there is none.
    conn_factory = (lambda: _same(conn)) if conn is not None else None
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futs = [
            pool.submit(
                _run_one, first_number + i, s, rows, snapshot, templates, as_of, incident_id, conn_factory
            )
            for i, s in enumerate(cut_result.cuts)
        ]
        return [p for p in (f.result() for f in futs) if p is not None]
