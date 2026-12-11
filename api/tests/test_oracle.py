"""Grade the learning loop against the three known causes (SPEC 12, "Grading").

The replay runs on the real tables with AGENT_MODE=stub (the deterministic matcher) and auto-approve. Two catalogs:
a test-only set of generic checks (always), and S2's `app.learning.catalog` once it exists.
"""

from datetime import UTC, datetime

import pytest

from app.agent.oracle import grade, replay
from app.constants import ORACLE_CAUSE_COUNTS
from app.pipeline.source import load_snapshot
from tests.learning_support import GENERIC_CATALOG, make_snapshot
from tests.s2_support import connect

START = datetime(2026, 4, 1, tzinfo=UTC)
END = datetime(2026, 10, 9, tzinfo=UTC)


@pytest.fixture(scope="module")
def conn():
    c = connect()
    yield c
    c.rollback()
    c.close()


def _check_grade(g, snap):
    for cid, n in ORACLE_CAUSE_COUNTS.items():
        c = next(x for x in g.causes if x.cause_id == cid)
        assert c.items == n, f"{cid}: the data has {c.items} items, the oracle says {n}"
        assert c.found, f"{cid}: no proposal covers {int(0.8 * n)} of its {n} items"
        assert c.recall >= 0.8 and c.template
        assert c.days_after_first_bad is not None and 0 <= c.days_after_first_bad <= 45
    assert len(g.wrong) <= 3, [r.proposal.scope for r in g.wrong]


def test_grade_counts_a_known_cause_and_ignores_the_rest():
    snap = make_snapshot()
    from app.agent.investigator import investigate
    from app.agent.oracle import Record
    from app.learning.cuts import build_feature_table, search_cuts
    from tests.learning_support import AS_OF

    rows = build_feature_table(snap)
    res = search_cuts(rows)
    props = investigate(None, snap, res, AS_OF, rows=rows, catalog=GENERIC_CATALOG)
    g = grade([Record(p, AS_OF, set()) for p in props], snap)
    three_a = next(c for c in g.causes if c.cause_id == "3a")
    assert three_a.found and three_a.template == "delivery_failed" and three_a.precision == 1.0
    assert not next(c for c in g.causes if c.cause_id == "1a").found  # nothing in this data to find
    assert g.wrong == []


def test_replay_finds_the_three_causes_with_generic_checks(conn):
    recs = replay(conn, START, END, catalog=GENERIC_CATALOG, step_days=2)
    g = grade(recs, load_snapshot(conn, END))
    print(g.as_dict())
    _check_grade(g, None)


def test_replay_finds_the_three_causes_with_the_real_catalog(conn):
    catalog = pytest.importorskip("app.learning.catalog", reason="S2's catalog is not merged yet")
    recs = replay(conn, START, END, catalog=catalog, step_days=2)
    g = grade(recs, load_snapshot(conn, END))
    print(g.as_dict())
    _check_grade(g, None)


def test_replay_retries_a_slice_whose_investigation_failed(conn):
    from app.agent import investigator as inv
    from app.agent.oracle import MAX_TRIES

    calls: list[str] = []

    def flaky(conn_, snap, res, as_of, **kw):
        out = []
        for s in res.cuts:
            key = inv.cut_key(s.cut)
            calls.append(key)
            if calls.count(key) < MAX_TRIES:
                out.append(inv.unscoped_proposal(1, s.cut, as_of))  # what a model timeout gives
        return out

    recs = replay(
        conn, START, datetime(2026, 7, 1, tzinfo=UTC), catalog=GENERIC_CATALOG, investigate_fn=flaky
    )
    assert recs == [] or all(r.proposal.scoped is False for r in recs)
    assert max(calls.count(k) for k in set(calls)) == MAX_TRIES  # tried again, then gave up
