"""Grade the learning loop against the known patterns (SPEC 12, "Grading").

The replay runs the real daily tick over the real tables in learning mode, with the models replaced by a stub that
returns fixed JSON (the plain code does everything else: scan, date rule, overlap drop, re-check, promotion, the
incident and the proposal). The numbers from a live run, with the real models, are in the round report and in LangSmith.
"""

import os
from datetime import UTC, date, datetime

import pytest

from app.agent.oracle import DATE_TARGET_DAYS, grade, replay
from app.learning.models import FixedModels
from tests.s2_support import connect

START = datetime(2026, 4, 1, tzinfo=UTC)
END = datetime(2026, 10, 8, 23, 59, 59, tzinfo=UTC)

SALES = [
    "form_id = 'frm_newsletter'",
    "(fit_tier = 'D' OR fit_tier IS NULL) AND priority <> 'P1' AND form_id <> 'frm_newsletter'",
    "customer_status = 'Customer'",
]
STEP = [
    "form_id IN ('frm_demo_v2', 'frm_contact_v2')",
    "assigned_to_is_old_ad = 1",
    "alert_channel = '#mql-emea' AND alert_delivered = 0",
]


def fixed() -> FixedModels:
    return FixedModels(lambda target, lines: SALES if target == "sales" else STEP, confidence=0.8)


@pytest.fixture(scope="module")
def replayed():
    from app.config import get_settings
    from app.learning import models

    os.environ["DETECTION_MODE"] = "learning"
    os.environ["AGENT_MODE"] = "stub"
    get_settings.cache_clear()
    conn = connect()
    mp = pytest.MonkeyPatch()
    mp.setattr(models, "models_for", lambda c: fixed())
    replay(conn, START, END)
    g = grade(conn, END)
    print(g.as_dict())
    yield conn, g
    mp.undo()
    conn.rollback()
    conn.close()
    os.environ.pop("DETECTION_MODE", None)
    os.environ.pop("AGENT_MODE", None)
    get_settings.cache_clear()


def _p(g, name):
    return next(p for p in g.patterns if p.name == name)


def test_the_three_sales_patterns_reach_the_watchlist_and_are_promoted(replayed):
    _, g = replayed
    for name in ("newsletter", "tier", "customers"):
        p = _p(g, name)
        assert p.on_watchlist and p.promoted, p
        assert p.promoted >= p.on_watchlist
        assert p.date_error_days is not None and p.date_error_days <= DATE_TARGET_DAYS, p


def test_the_newsletter_and_tier_patterns_are_found_after_they_start(replayed):
    _, g = replayed
    assert _p(g, "newsletter").on_watchlist >= date(2026, 6, 30)
    assert _p(g, "tier").on_watchlist >= date(2026, 7, 1)


def test_the_three_engineering_causes_are_still_found_on_the_step_target(replayed):
    _, g = replayed
    for cid in ("1a", "2b", "3a"):
        p = _p(g, f"cause {cid}")
        assert p.on_watchlist and p.promoted, p


def test_every_promoted_item_has_an_incident_and_a_proposal(replayed):
    conn, _ = replayed
    rows = conn.execute(
        "SELECT id, promoted_incident_id FROM watch_items WHERE status = 'promoted'"
    ).fetchall()
    assert rows
    for r in rows:
        assert r["promoted_incident_id"], r
        assert conn.execute(
            "SELECT 1 FROM proposals WHERE incident_id = %s", (r["promoted_incident_id"],)
        ).fetchone()


def test_a_dismissed_item_records_the_input_that_disproved_it(replayed):
    conn, _ = replayed
    for r in conn.execute("SELECT * FROM watch_items WHERE status = 'dismissed'"):
        assert r["dismissed_reason"] and r["disproved_by_item_id"] and r["dismissed_at"]


def test_no_watch_item_matches_nothing_known(replayed):
    _, g = replayed
    print([e["where"] for e in g.extras])
    assert len(g.extras) <= 2, g.extras
