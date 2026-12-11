"""The investigator on a hand-built snapshot: the stub matcher, the live graph with a scripted model, and the guards."""

import json

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from app.agent import investigator as inv
from app.agent.investigator import LiveInvestigator, StubInvestigator, _Hyp, _Plan, cut_key, investigate
from app.learning.cuts import CutResult, build_feature_table, search_cuts
from tests.learning_support import AS_OF, CATALOG, fake_conn_factory, make_snapshot


@pytest.fixture(scope="module")
def world():
    snap = make_snapshot()
    rows = build_feature_table(snap)
    res = search_cuts(rows)
    return snap, rows, res


def test_search_finds_the_broken_channel(world):
    _, _, res = world
    top = res.cuts[0].cut
    assert top.purity >= 0.95 and top.support >= 60
    names = {(c.dimension, c.value) for c in top.conditions}
    assert names & {("notification_delivered", "false"), ("notification_error", "channel_not_found")}


def test_stub_picks_the_template_that_covers_the_cut(world):
    snap, rows, res = world
    p = StubInvestigator().investigate(1, res.cuts[0], rows, snap, CATALOG, AS_OF)
    assert p.scoped and p.check.template == "delivery_failed" and p.check.status == "proposed"
    assert p.backtest.caught >= len(res.cuts[0].item_ids) and p.backtest.false_positives == 0
    assert p.backtest.earliest_catch_lead_hours and p.backtest.earliest_catch_lead_hours > 0
    assert p.fix.owner == "external" and p.fix.affected_rows == res.cuts[0].cut.support
    assert p.prevention.owner == "internal" and p.hypotheses[0].verdict == "supported"


def test_stub_proposes_nothing_when_no_template_fits(world):
    snap, rows, res = world
    assert (
        StubInvestigator().investigate(
            1, res.cuts[0], rows, snap, {"never_matches": CATALOG["never_matches"]}, AS_OF
        )
        is None
    )


def test_investigate_entry_point_in_stub_mode(world):
    snap, rows, res = world
    out = investigate(None, snap, res, AS_OF, rows=rows, catalog=CATALOG)
    assert [p.check.template for p in out] == ["delivery_failed"]
    assert out[0].proposal_id == "PRP-DRAFT-1" and out[0].check.check_id == "CHK-DRAFT-1"


def test_no_cut_at_all_gives_no_proposal_and_a_partial_cut_gives_an_unscoped_one(world):
    snap, rows, res = world
    assert investigate(None, snap, CutResult([], None, 0, 0), AS_OF, rows=rows, catalog=CATALOG) == []
    partial = res.cuts[0].cut
    out = investigate(None, snap, CutResult([], partial, 100, 0), AS_OF, rows=rows, catalog=CATALOG)
    assert len(out) == 1 and not out[0].scoped and out[0].check is None and out[0].scope == partial


class ScriptedLLM(BaseChatModel):
    """Asks for try_check once, then answers with the plan it was built with."""

    model_name: str = "scripted"
    plan: dict
    asked: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        if any(isinstance(m, ToolMessage) for m in messages):
            msg = AIMessage("enough")
        else:
            msg = AIMessage(
                "",
                tool_calls=[
                    {
                        "name": "try_check",
                        "args": {"template_id": "delivery_failed", "params_json": "{}"},
                        "id": "t1",
                    },
                    {"name": "notifications_log", "args": {}, "id": "t2"},
                ],
            )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools, **kw):
        return self

    def with_structured_output(self, schema, **kw):
        def out(msgs):
            self.asked.append([m.content for m in msgs if isinstance(m, ToolMessage)])
            return _Plan(**self.plan)

        return RunnableLambda(out)


def _plan(**over):
    base = dict(
        hypotheses=[
            _Hyp(
                statement="Alerts to the channel fail.", verdict="supported", evidence="channel_not_found",
                tools_used=["try_check", "notifications_log"],
            ),
            _Hyp(statement="Reps ignore the leads.", verdict="refuted", evidence="other channels are worked"),
        ],
        template_id="delivery_failed", params_json="{}", check_name="Delivery failed",
        prevention="Flag undelivered alerts.", fix_description="Restore the channel.",
        fix_request_text="Please restore the channel.",
    )  # fmt: skip
    base.update(over)
    return {**base, "hypotheses": [h.model_dump() for h in base["hypotheses"]]}


def _live(world, **over):
    snap, rows, res = world
    llm = ScriptedLLM(plan=_plan(**over), asked=[])
    p = LiveInvestigator(llm=llm, trace=False, conn_factory=fake_conn_factory).investigate(
        1, res.cuts[0], rows, snap, CATALOG, AS_OF
    )
    return p, llm


def test_live_graph_runs_lookups_then_builds_the_proposal(world):
    p, llm = _live(world)
    probe = json.loads(llm.asked[0][0])  # try_check result as the model saw it
    assert probe["flagged_inside_slice"] == probe["slice_size"] and probe["flagged_outside_slice_worked"] == 0
    assert p.check.template == "delivery_failed" and p.check.name == "Delivery failed"
    assert p.backtest.false_positives == 0 and p.fix.request_text == "Please restore the channel."
    supported = p.hypotheses[0]
    assert supported.verdict == "supported" and {lk.name for lk in supported.evidence} >= {
        "try_check",
        "finding",
    }
    assert p.hypotheses[1].verdict == "refuted"


def test_a_check_that_misses_the_cut_means_no_proposal(world):
    assert _live(world, template_id="never_matches")[0] is None
    assert _live(world, template_id="")[0] is None


def test_unknown_template_and_bad_params_do_not_crash(world):
    assert _live(world, template_id="made_up")[0] is None
    p, _ = _live(world, params_json="not json")
    assert p.check.params == {}
    p, _ = _live(world, params_json='{"channel": "#mql-emea", "bogus": 1}')
    assert p.check.params == {"channel": "#mql-emea"}


def test_no_supported_hypothesis_means_no_proposal(world):
    h = [_Hyp(statement="Leads are ignored by policy.", verdict="inconclusive", evidence="no failure found")]
    assert _live(world, hypotheses=h)[0] is None


def test_live_failure_falls_back_to_an_unscoped_proposal(world, settings, monkeypatch):
    settings(agent_mode="live")
    snap, rows, res = world

    class Boom:
        def __init__(self, **kw): ...

        def investigate(self, *a, **k):
            raise RuntimeError("model down")

    monkeypatch.setattr(inv, "LiveInvestigator", Boom)
    out = investigate(None, snap, res, AS_OF, rows=rows, catalog=CATALOG)
    assert len(out) == len(res.cuts) and all(not p.scoped and p.check is None for p in out)
    assert out[0].scope == res.cuts[0].cut


def test_live_timeout_falls_back(world, settings, monkeypatch):
    import time

    settings(agent_mode="live")
    snap, rows, res = world
    monkeypatch.setattr(inv, "INVESTIGATE_TIMEOUT_S", 0.05)

    class Slow:
        def __init__(self, **kw): ...

        def investigate(self, *a, **k):
            time.sleep(0.5)

    monkeypatch.setattr(inv, "LiveInvestigator", Slow)
    out = investigate(None, snap, CutResult(res.cuts[:1], None, 0, 0), AS_OF, rows=rows, catalog=CATALOG)
    assert len(out) == 1 and not out[0].scoped


def test_try_check_rejects_unknown_template_and_params(world):
    snap, rows, res = world
    tools = {
        t.name: t
        for t in inv._investigation_tools(snap, rows, res.cuts[0], CATALOG, AS_OF, fake_conn_factory)
    }
    assert "unknown template_id" in tools["try_check"].invoke({"template_id": "nope"})
    assert "unknown params" in tools["try_check"].invoke(
        {"template_id": "delivery_failed", "params_json": '{"x": 1}'}
    )


def test_cut_key_is_order_free(world):
    c = world[2].cuts[0].cut
    flipped = c.model_copy(update={"conditions": list(reversed(c.conditions))})
    assert cut_key(c) == cut_key(flipped)


def test_empty_parameters_mean_unrestricted(world):
    p, _ = _live(world, params_json='{"channel": ""}')
    assert p.check.params == {} and p.backtest.caught > 0


def test_a_too_narrow_parameter_falls_back_to_unrestricted(world):
    p, _ = _live(world, params_json='{"channel": "#mql-na"}')  # the broken channel is #mql-emea
    assert p.check.params == {} and p.backtest.caught >= world[2].cuts[0].cut.support
