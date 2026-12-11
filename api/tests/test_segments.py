"""Segments (SPEC 12 steps 3 and 4): the clause grammar, the date rule and the scan. Pure code, no database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.learning import segments as S

COLS = {"fit_tier", "priority", "form_id", "has_account", "customer_status", "title"}
T0 = datetime(2026, 6, 1, 9, tzinfo=UTC)


def row(i: int, *, bad: bool, **kw) -> dict:
    return {
        "item_id": f"I{i:03d}",
        "ts": T0 + timedelta(hours=i),
        "outcome": "unworked" if bad else "worked",
        "step_failed": None,
        "fit_tier": "A",
        "priority": "P2",
        "form_id": "f1",
        "has_account": 1,
        "customer_status": "Prospect",
        **kw,
    }


# ---------------------------------------------------------------- the grammar
def test_a_clause_with_lists_negation_and_nulls_parses_and_matches():
    w = "(fit_tier = 'D' OR fit_tier IS NULL) AND priority <> 'P1' AND form_id NOT IN ('news')"
    ok = S.compile_where(w, COLS)
    assert ok({"fit_tier": "D", "priority": "P2", "form_id": "f1"})
    assert ok({"fit_tier": None, "priority": "P2", "form_id": "f1"})
    assert not ok({"fit_tier": "A", "priority": "P2", "form_id": "f1"})
    assert not ok({"fit_tier": "D", "priority": "P1", "form_id": "f1"})
    assert not ok({"fit_tier": "D", "priority": "P2", "form_id": "news"})


def test_sql_null_rules_hold_for_comparisons():
    ne = S.compile_where("priority <> 'P1'", COLS)
    assert not ne({"priority": None})  # an empty value is not "not P1"
    assert S.compile_where("priority IS NOT NULL", COLS)({"priority": "P2"})


def test_numbers_and_booleans_compare_as_numbers():
    f = S.compile_where("has_account = 0", COLS)
    assert f({"has_account": 0}) and not f({"has_account": 1})
    assert S.compile_where("has_account = false", COLS)({"has_account": 0})


@pytest.mark.parametrize(
    "bad",
    [
        "nope = 1",  # a column outside the allowed set
        "fit_tier = 'D'; DROP TABLE x",
        "fit_tier LIKE 'D%'",
        "fit_tier > 2",
        "fit_tier = 'A' OR",
        "(fit_tier = 'A'",
        "fit_tier = 'A' AND priority = 'P1' AND form_id = 'x' AND title = 'y' AND has_account = 1",  # 5 conditions
        "SELECT 1",
    ],
)
def test_text_outside_the_grammar_is_refused(bad):
    with pytest.raises(S.SegmentError):
        S.parse(bad, COLS)


def test_a_quote_inside_a_value_survives():
    f = S.compile_where("title = 'O''Brien'", COLS)
    assert f({"title": "O'Brien"})


def test_the_segment_reads_as_a_plain_sentence_and_as_conditions():
    n = S.parse("(fit_tier = 'D' OR fit_tier IS NULL) AND priority <> 'P1'", COLS)
    assert S.text_of(n) == "fit tier is D or fit tier is not set; priority is not P1"
    conds = S.conditions_of(n)
    assert [c.dimension for c in conds] == ["fit_tier", "priority"]
    assert conds[1].value == "not P1"
    assert S.text_of(S.parse("has_account = 0", COLS)) == "has account is 0"


def test_clause_key_ignores_case_and_spacing():
    assert S.clause_key("A  =  'x'") == S.clause_key("a = 'x'")


# ---------------------------------------------------------------- the date rule
def test_the_start_is_the_first_input_of_the_pure_stretch():
    rows = [row(i, bad=i >= 4) for i in range(10)]  # 4 worked, then 6 unworked
    m = S.best_start(rows, S.SALES)
    assert m and m.n_after == 6 and m.bad_after == 6 and m.share_before == 0.0 and m.first_bad_id == "I004"
    assert m.start == "2026-06-01"


def test_a_segment_needs_watch_min_inputs_after_the_date():
    assert S.best_start([row(i, bad=i >= 7) for i in range(10)], S.SALES) is None  # only 3 after


def test_one_worked_input_at_the_end_means_no_pure_stretch():
    assert S.best_start([row(i, bad=i != 9) for i in range(10)], S.SALES) is None


def test_the_share_before_counts_unworked_inputs_before_the_date():
    rows = [row(i, bad=(i % 2 == 0 and i < 6) or i >= 6) for i in range(12)]
    m = S.best_start(rows, S.SALES)
    assert m.n_before and 0 < m.share_before < 1


def test_the_step_target_counts_failed_steps_as_bad():
    rows = [row(i, bad=False, step_failed="alert_failed" if i >= 3 else None) for i in range(10)]
    m = S.best_start(rows, S.STEP)
    assert m and m.n_after == 7 and m.first_bad_id == "I003"


# ---------------------------------------------------------------- the scan
def test_the_scan_lists_values_that_are_entirely_bad_from_a_date_on():
    rows = []
    for i in range(40):
        news = i % 2 == 0
        rows.append(row(i, bad=news and i >= 10, form_id="news" if news else "f1"))
    lines = S.scan(rows, S.SALES, ["form_id", "priority"])
    assert [ln["clause"] for ln in lines] == ["form_id = 'news'"]
    assert lines[0]["measure"].start == "2026-06-01"


def test_a_column_of_ids_is_not_a_slice():
    rows = [row(i, bad=True, title=f"t{i}") for i in range(100)]
    assert S.scan(rows, S.SALES, ["title"]) == []


def test_an_empty_value_scans_as_is_null():
    rows = [row(i, bad=True, fit_tier=None if i % 2 else "A") for i in range(30)]
    clauses = [ln["clause"] for ln in S.scan(rows, S.SALES, ["fit_tier"])]
    assert "fit_tier IS NULL" in clauses


def test_inputs_with_an_open_window_or_excluded_are_not_judged():
    rows = [row(i, bad=True) for i in range(10)]
    rows[5]["outcome"] = "within_window"
    rows[6]["outcome"] = "excluded"
    m = S.best_start([r for r in rows if S.SALES.base(r)], S.SALES)
    assert m.n_after == 8
