"""The three model calls of the segment method (SPEC 12 step 3): proposer, refine and rater.

`gpt-4.1-mini`, temperature 0, 60 s timeout, traced in LangSmith (tags `segment`, the call kind, `env`), and cached by
the hash of the call's inputs in `llm_cache`, like diagnoses. `AGENT_MODE=stub` and tests never reach a model:
`StubModels` is deterministic, and tests use `FixedModels`, which returns fixed JSON. `cache_only` answers from the
cache and returns nothing on a miss.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Protocol

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.constants import PROMOTE_MIN
from app.learning import columns as cols

TIMEOUT_S = 60
MAX_SEGMENTS = 8

TARGET_BRIEF = {
    "sales": (
        "You help find out why sales is not working some inputs in a B2B funnel. The system worked for these inputs "
        "(no failed step), the sales window closed, and sales did not act. Something about them is being skipped, "
        "possibly deliberately and only from a certain date."
    ),
    "step": (
        "You help find out why a system step fails for some inputs in a B2B funnel (the MQL was not created, the "
        "lead was not routed to an account director or went to a departed one, or the Slack alert was not "
        "delivered). Something about these inputs makes the step fail, possibly only from a certain date."
    ),
}
BAD = {"sales": "unworked", "step": "failing"}

PROPOSE = """{brief}

Columns you can use in a segment, grouped by the thing they describe. Some things depend on others: a property of an \
account cannot exist without the account, so the account is more structural than any of its properties.
{guide}

Plain code scanned single values and found these that are almost entirely {bad} from some date on (each line gives \
the date plain code found, the count after it, and the {bad} share before it):
{lines}

Propose segments worth testing. A segment is a WHERE clause over those columns: up to four conditions, several \
values of one column (IN), negation (<>, NOT IN, IS NULL), AND and OR with parentheses. Do not use date columns; \
plain code finds the date.

What a good segment looks like: after its date it is 100% {bad} and it is a rule a person could plausibly apply. \
Describe each fact once, at the most structural level that carries it: when several columns describe the same inputs \
because one underlies the others, give one segment on the underlying thing, not one per column. Do not ask questions.

Reply with one JSON object only: {{"segments":[{{"where":"...","why":"<one sentence>"}}]}}, at most 8 segments."""

REFINE = """This segment is not fully {bad} from {start}: {nw} inputs inside it after that date were not.

Segment: {where}
Columns that tell those inputs apart from the {bad} ones in the same segment (share among the others / share among \
the {bad} ones):
{diff}

Revise the segment so that, from its date on, it keeps the {bad} inputs and drops the others, with as few conditions \
as possible and without losing much size. If no column cleanly separates them, return the segment unchanged. Reply \
with one JSON object only: {{"where":"..."}}"""

RATE = """You rate candidate explanations for why inputs of a B2B funnel are {bad}. Plain code measured each on real \
data: the date from which it is entirely {bad}, the inputs after that date, the {bad} share before it (low before \
and 100% after means a real change), and overlap with other segments.

{items}

Rate each from 0 to 1 for being a real, deliberate pattern: large, pure, a visible change at the date, simple, and \
structural (about what the lead is, not an incidental field). Rate lower a segment that restates another one with \
different columns. Reply with one JSON object only: {{"ratings":[{{"id":0,"confidence":0.0,"reason":"<short>"}}]}}"""


class Models(Protocol):
    def propose(self, target: str, lines: str) -> list[dict]: ...
    def refine(self, target: str, start: str, nw: int, where: str, diff: str) -> str | None: ...
    def rate(self, target: str, items: list[dict]) -> dict[int, tuple[float, str]]: ...


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        out = json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}


def _ratings(d: dict) -> dict[int, tuple[float, str]]:
    out = {}
    for r in d.get("ratings", []):
        try:
            out[int(r["id"])] = (max(0.0, min(1.0, float(r.get("confidence", 0)))), str(r.get("reason", "")))
        except (KeyError, TypeError, ValueError):
            continue
    return out


class _Base:
    """Prompts and parsing; subclasses supply `_ask(kind, prompt) -> dict`."""

    def _ask(self, kind: str, prompt: str) -> dict:
        raise NotImplementedError

    def propose(self, target: str, lines: str) -> list[dict]:
        prompt = PROPOSE.format(
            brief=TARGET_BRIEF[target], guide=cols.guide(target), bad=BAD[target], lines=lines or "none"
        )
        segs = self._ask("propose", prompt).get("segments", [])
        return [s for s in segs if isinstance(s, dict) and isinstance(s.get("where"), str)][:MAX_SEGMENTS]

    def refine(self, target: str, start: str, nw: int, where: str, diff: str) -> str | None:
        prompt = REFINE.format(bad=BAD[target], start=start, nw=nw, where=where, diff=diff)
        w = self._ask("refine", prompt).get("where")
        return w if isinstance(w, str) else None

    def rate(self, target: str, items: list[dict]) -> dict[int, tuple[float, str]]:
        if not items:
            return {}
        prompt = RATE.format(bad=BAD[target], items=json.dumps(items, default=str))
        return _ratings(self._ask("rate", prompt))


class FixedModels(_Base):
    """Fixed answers, for tests: `proposals` (a list of segments or a function of the scan text), `refinements`
    (where -> revised where) and `confidence` (a number, or a function of the clause)."""

    def __init__(self, proposals, refinements=None, confidence=0.8, reason="fixed"):
        self.proposals = proposals
        self.refinements = refinements or {}
        self.confidence = confidence
        self.reason = reason
        self.calls: list[str] = []

    def propose(self, target, lines):
        self.calls.append("propose")
        p = self.proposals(target, lines) if callable(self.proposals) else self.proposals
        return [{"where": w, "why": "fixed"} if isinstance(w, str) else w for w in p]

    def refine(self, target, start, nw, where, diff):
        self.calls.append("refine")
        return self.refinements.get(where)

    def rate(self, target, items):
        self.calls.append("rate")
        c = self.confidence
        return {i["id"]: ((c(i["where"]) if callable(c) else c), self.reason) for i in items}


class StubModels(_Base):
    """No model: every single-value line the scan found is a segment, and the rating is a fixed rule of the numbers
    (15 inputs or more: 0.7; fewer: 0.3, below the watch line). The plain code downstream does the rest."""

    def propose(self, target, lines):
        out = []
        for ln in lines.splitlines():
            clause = ln.split(": from ", 1)[0]
            if clause:
                out.append(
                    {"where": clause, "why": "Every input with this value is bad from the start date."}
                )
        return out[:MAX_SEGMENTS]

    def refine(self, target, start, nw, where, diff):
        return None

    def rate(self, target, items):
        return {
            i["id"]: (0.7 if i.get("n_after", 0) >= PROMOTE_MIN else 0.3, "Rated by the stub rule.")
            for i in items
        }


class CachedModels(_Base):
    """Live calls, cached in `llm_cache` by the hash of kind, model and prompt."""

    def __init__(self, conn, *, live: bool):
        self.conn = conn
        self.live = live
        self.model = get_settings().openai_model

    def _key(self, kind: str, prompt: str) -> str:
        return hashlib.sha256(f"{kind}|{self.model}|{prompt}".encode()).hexdigest()

    def _ask(self, kind: str, prompt: str) -> dict:
        from app.db import connection  # noqa: PLC0415

        key = self._key(kind, prompt)
        # The cache has its own connection: it commits at once, so a replay that rolls back keeps what it paid for.
        with connection() as c:
            hit = c.execute("SELECT response FROM llm_cache WHERE key = %s", (key,)).fetchone()
        if hit:
            return hit["response"]
        if not self.live:
            return {}
        resp, trace_url = self._call(kind, prompt)
        if resp:
            with connection() as c:
                c.execute(
                    "INSERT INTO llm_cache (key, kind, model, response, trace_url) VALUES (%s,%s,%s,%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (key, kind, self.model, Jsonb(resp), trace_url),
                )
        return resp

    def _call(self, kind: str, prompt: str) -> tuple[dict, str | None]:
        from langchain_core.messages import HumanMessage  # noqa: PLC0415
        from langchain_openai import ChatOpenAI  # noqa: PLC0415

        from app.agent.tracing import start_trace  # noqa: PLC0415

        s = get_settings()
        llm = ChatOpenAI(
            model=self.model, api_key=s.openai_api_key, temperature=0, timeout=TIMEOUT_S, max_retries=0
        )
        trace = start_trace()
        config: dict[str, Any] = {
            "run_name": f"funnel-doctor-segment-{kind}",
            "tags": ["segment", kind, f"env:{s.app_env}"],
            "metadata": {"kind": kind, "env": s.app_env},
        }
        if trace:
            config["callbacks"] = [trace.tracer]
        try:
            out = llm.invoke([HumanMessage(prompt)], config=config)
        except Exception:  # a failed call finds nothing this tick; the line is tried again on a later tick
            return {}, None
        return _json(str(out.content)), (trace.url() if trace else None)


def models_for(conn) -> Models:
    mode = get_settings().agent_mode
    if mode == "live":
        return CachedModels(conn, live=True)
    if mode == "cache_only":
        return CachedModels(conn, live=False)
    return StubModels()
