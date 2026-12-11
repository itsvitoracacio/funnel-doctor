"""Scope search on synthetic rows: pure cuts of one and two conditions, nothing to find, and chance matches."""

import random
from datetime import UTC, datetime, timedelta

from app.learning.cuts import search_cuts

T0 = datetime(2026, 5, 1, tzinfo=UTC)


def _rows(n: int, make, seed: int = 1) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        r = {
            "item_id": f"I{i:04d}",
            "ts": T0 + timedelta(hours=i),
            "channel": rng.choice(["email", "slack", "sms"]),
            "region": rng.choice(["na", "emea", "apac", "latam"]),
            "tier": rng.choice(["A", "B", "C"]),
            "form": rng.choice(["f1", "f2", "f3", "f4"]),
        }
        r["unexplained"] = make(r, i, rng)
        r["unworked"] = r["unexplained"]
        rows.append(r)
    return rows


def test_one_condition_cut_is_found_with_its_start():
    rows = _rows(600, lambda r, i, rng: r["form"] == "f2" and i >= 200)
    res = search_cuts(rows)
    assert res.scoped and not res.unscoped
    top = res.cuts[0].cut
    assert [(c.dimension, c.value) for c in top.conditions] == [("form", "f2")]
    assert top.purity == 1.0 and top.support == top.total
    assert top.starts_at == rows[200 + next(k for k in range(400) if rows[200 + k]["form"] == "f2")]["ts"]
    assert res.covered == res.unexplained


def test_only_a_two_condition_cut_explains_the_data():
    rows = _rows(1200, lambda r, i, rng: r["channel"] == "slack" and r["region"] == "emea")
    res = search_cuts(rows)
    assert res.scoped
    top = res.cuts[0].cut
    assert {(c.dimension, c.value) for c in top.conditions} == {("channel", "slack"), ("region", "emea")}
    assert top.purity >= 0.95


def test_nothing_to_find_is_unscoped_with_a_partial_cut():
    rows = _rows(800, lambda r, i, rng: rng.random() < 0.3)
    res = search_cuts(rows)
    assert not res.scoped and res.unscoped
    assert res.best_partial is not None and res.best_partial.purity < 0.95
    assert res.covered == 0


def test_two_causes_are_found_one_after_the_other():
    rows = _rows(1500, lambda r, i, rng: r["form"] == "f1" or (r["channel"] == "sms" and r["tier"] == "C"))
    res = search_cuts(rows)
    found = [{(c.dimension, c.value) for c in s.cut.conditions} for s in res.cuts]
    assert {("form", "f1")} in found
    assert {("channel", "sms"), ("tier", "C")} in found
    assert res.covered == res.unexplained


def test_a_small_cut_below_min_support_is_ignored():
    rows = _rows(600, lambda r, i, rng: r["form"] == "f3" and i < 40)
    assert not search_cuts(rows, min_support=100).scoped


def test_chance_matches_is_reported_and_zero_for_a_real_cause():
    rows = _rows(600, lambda r, i, rng: r["form"] == "f2")
    res = search_cuts(rows)
    assert res.cuts[0].cut.chance_matches == 0


def test_search_is_deterministic():
    rows = _rows(900, lambda r, i, rng: r["channel"] == "slack" and r["region"] == "emea")
    a, b = search_cuts(rows), search_cuts(list(reversed(rows)))
    assert [s.cut.model_dump() for s in a.cuts] == [s.cut.model_dump() for s in b.cuts]


def test_structural_cut_beats_attribute_cut_on_a_tie():
    """`has_account = false` and `customer_status = none` hold the same rows; the structural one must win."""
    rows = _rows(600, lambda r, i, rng: False)
    for i, r in enumerate(rows):
        orphan = i % 5 == 0 and i >= 100
        r["has_account"] = not orphan
        r["customer_status"] = "none" if orphan else rng_status(i)
        r["unexplained"] = r["unworked"] = orphan
    res = search_cuts(rows)
    top = res.cuts[0].cut
    assert [(c.dimension, c.value) for c in top.conditions] == [("has_account", "false")]
    assert res.cuts[0].alternatives and any(
        [(c.dimension, c.value) for c in a.conditions] == [("customer_status", "none")]
        for a in res.cuts[0].alternatives
    )


def rng_status(i: int) -> str:
    return ["Customer", "Prospect"][i % 2]
