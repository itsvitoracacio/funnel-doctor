"""The segment method each tick (SPEC 12 steps 3 and 4) over synthetic rows, with models that return fixed JSON.

Needs the local database for the watch tables; each test rolls back."""

from datetime import UTC, datetime, timedelta

import pytest

from app.learning import finder
from app.learning.models import FixedModels
from tests.s2_support import connect

T0 = datetime(2026, 6, 1, 9, tzinfo=UTC)


@pytest.fixture
def conn():
    c = connect()
    c.execute("TRUNCATE watch_items, watch_seen")
    yield c
    c.rollback()
    c.close()


def make_rows(
    n: int, *, news_from: int = 20, worked_news: set[int] | None = None, p1: set[int] | None = None
):
    """`n` inputs one hour apart. Every third input is the newsletter form; from input `news_from` on, those are
    never worked. Everything else is worked."""
    rows = []
    for i in range(n):
        news = i % 3 == 0
        bad = news and i >= news_from and i not in (worked_news or set())
        rows.append(
            {
                "item_id": f"I{i:03d}",
                "ts": T0 + timedelta(hours=i),
                "outcome": "unworked" if bad else "worked",
                "step_failed": None,
                "form_id": "news" if news else "demo",
                "priority": "P1" if i in (p1 or set()) else "P2",
                "fit_tier": "A" if i % 2 else "D",
            }
        )
    return rows


def eligible(rows):
    return {r["item_id"] for r in rows if r["outcome"] == "unworked"}


def at(rows):
    return rows[-1]["ts"]


def test_a_rated_segment_goes_on_the_list_and_nothing_else_does(conn):
    rows = make_rows(60)
    m = FixedModels(["form_id = 'news'"], confidence=0.8)
    out = finder.run(conn, rows, at(rows), m, eligible(rows))
    items = conn.execute("SELECT * FROM watch_items").fetchall()
    assert [i["where_clause"] for i in items] == ["form_id = 'news'"] and len(out.registered) == 1
    it = items[0]
    assert it["status"] == "suspected" and it["target"] == "sales" and it["confidence"] == 0.8
    assert it["n_after"] == 13 and it["unworked_after"] == 13 and it["start_date"] == rows[21]["ts"].date()
    assert it["segment"]["where_text"] == "form id is news" and it["segment"]["starts_at"]


def test_a_segment_rated_below_the_line_is_not_listed(conn):
    rows = make_rows(60)
    finder.run(conn, rows, at(rows), FixedModels(["form_id = 'news'"], confidence=0.49), eligible(rows))
    assert conn.execute("SELECT count(*) n FROM watch_items").fetchone()["n"] == 0


def test_text_the_grammar_refuses_is_ignored(conn):
    rows = make_rows(60)
    m = FixedModels(["form_id = 'news'; DROP TABLE x", "unknown_col = 1", "form_id LIKE 'n%'"])
    finder.run(conn, rows, at(rows), m, eligible(rows))
    assert conn.execute("SELECT count(*) n FROM watch_items").fetchone()["n"] == 0


def test_the_models_run_once_per_target_and_not_again_for_lines_already_judged(conn):
    rows = make_rows(60)
    m = FixedModels(["form_id = 'news'"])
    out = finder.run(conn, rows, at(rows), m, eligible(rows))
    assert out.model_runs == 1 and m.calls == ["propose", "rate"]
    again = finder.run(conn, rows, at(rows), m, eligible(rows))
    assert again.model_runs == 0 and m.calls == ["propose", "rate"]  # nothing new to judge: plain code only


def test_a_line_judged_again_only_after_it_doubles(conn):
    small = make_rows(40)
    m = FixedModels(["form_id = 'news'"], confidence=0.3)  # judged and not listed
    finder.run(conn, small, at(small), m, eligible(small))
    same = make_rows(43)
    assert finder.run(conn, same, at(same), m, eligible(same)).model_runs == 0
    grown = make_rows(90)
    assert finder.run(conn, grown, at(grown), m, eligible(grown)).model_runs == 1


def test_a_segment_already_listed_is_not_added_twice(conn):
    rows = make_rows(60)
    m = FixedModels(["form_id = 'news'", "form_id IN ('news')", "FORM_ID = 'news'"])
    finder.run(conn, rows, at(rows), m, eligible(rows))
    assert conn.execute("SELECT count(*) n FROM watch_items").fetchone()["n"] == 1


def test_a_segment_that_restates_another_is_dropped_keeping_the_simplest(conn):
    rows = make_rows(60)
    m = FixedModels(["form_id = 'news' AND priority = 'P2'", "form_id = 'news'"])
    finder.run(conn, rows, at(rows), m, eligible(rows))
    assert [r["where_clause"] for r in conn.execute("SELECT where_clause FROM watch_items")] == [
        "form_id = 'news'"
    ]


# ---------------------------------------------------------------- re-check
def _listed(conn, rows, m=None):
    finder.run(conn, rows, at(rows), m or FixedModels(["form_id = 'news'"]), eligible(rows))
    return conn.execute("SELECT * FROM watch_items").fetchone()


def test_an_input_worked_after_the_start_dismisses_the_item_and_names_it(conn):
    rows = make_rows(60)
    it = _listed(conn, rows)
    later = make_rows(70, worked_news={63})
    out = finder.recheck(conn, later, at(later), eligible(later))
    row = conn.execute("SELECT * FROM watch_items WHERE id = %s", (it["id"],)).fetchone()
    assert out.dismissed == [it["id"]] and row["status"] == "dismissed"
    assert row["disproved_by_item_id"] == "I063" and "worked by sales" in row["dismissed_reason"]
    assert row["dismissed_at"] == at(later)


def test_a_dismissed_item_is_not_checked_again_and_cannot_return_with_the_same_start(conn):
    rows = make_rows(60)
    _listed(conn, rows)
    later = make_rows(70, worked_news={63})
    finder.recheck(conn, later, at(later), eligible(later))
    again = make_rows(80, worked_news={63})
    finder.run(conn, again, at(again), FixedModels(["form_id = 'news'"]), eligible(again))
    rows_ = conn.execute("SELECT status, start_date FROM watch_items ORDER BY id").fetchall()
    assert rows_[0]["status"] == "dismissed"
    assert (
        len(rows_) == 2
        and rows_[1]["status"] == "suspected"
        and rows_[1]["start_date"] > rows_[0]["start_date"]
    )


def test_the_counts_follow_the_data_while_the_item_waits(conn):
    rows = make_rows(45)
    it = _listed(conn, rows, FixedModels(["form_id = 'news'"]))
    more = make_rows(52)
    finder.recheck(conn, more, at(more), eligible(more))
    row = conn.execute("SELECT * FROM watch_items WHERE id = %s", (it["id"],)).fetchone()
    assert row["n_after"] > it["n_after"] and row["last_checked_at"] == at(more)


# ---------------------------------------------------------------- promotion
def test_an_item_with_fifteen_free_unworked_inputs_is_promoted(conn):
    rows = make_rows(80)
    out = finder.run(conn, rows, at(rows), FixedModels(["form_id = 'news'"]), eligible(rows))
    assert len(out.promoted) == 1 and len(out.promoted[0].item_ids) >= 15
    assert (
        out.promoted[0].where == "form_id = 'news'"
        and out.promoted[0].segment.where_text == "form id is news"
    )


def test_fewer_than_fifteen_does_not_promote(conn):
    rows = make_rows(60)
    assert finder.run(conn, rows, at(rows), FixedModels(["form_id = 'news'"]), eligible(rows)).promoted == []


def test_inputs_an_incident_already_holds_do_not_count(conn):
    rows = make_rows(80)
    held = {r["item_id"] for r in rows if r["outcome"] == "unworked"}
    out = finder.run(conn, rows, at(rows), FixedModels(["form_id = 'news'"]), set())
    assert out.promoted == [] and held


def test_an_unworked_p1_input_promotes_its_segment_at_one(conn):
    rows = make_rows(48, p1={45})
    assert rows[45]["outcome"] == "unworked"
    out = finder.run(conn, rows, at(rows), FixedModels(["form_id = 'news'"]), eligible(rows))
    assert len(out.promoted) == 1


# ---------------------------------------------------------------- refine, step target
def test_the_step_target_judges_failed_steps_not_sales(conn):
    rows = make_rows(60)
    for r in rows:
        r["outcome"] = "worked"
        r["step_failed"] = "alert_failed" if r["form_id"] == "news" and int(r["item_id"][1:]) >= 20 else None
    out = finder.run(
        conn,
        rows,
        at(rows),
        FixedModels(lambda target, lines: ["form_id = 'news'"] if target == "step" else []),
        set(),
    )
    it = conn.execute("SELECT * FROM watch_items").fetchone()
    assert it["target"] == "step" and out.registered
