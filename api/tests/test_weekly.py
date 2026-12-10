"""Weekly report: the brief's definition of done, and the published SQL against the API numbers."""

import time
from datetime import date

import pytest
from fastapi.testclient import TestClient
from s1_db import conn, utc  # noqa: F401

from app import mock
from app.main import app

client = TestClient(app)
FINAL = "2026-10-09T00:00:00Z"  # every response window is closed
SIM_END = "2026-10-01T00:00:00Z"


@pytest.fixture(autouse=True)
def _db(conn):  # noqa: F811
    """Skip the whole module without a database."""


def get(path, **params):
    r = client.get(path, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_recomputed_equals_reported_in_27_of_27_weeks():
    checks = get("/api/weekly/verify", as_of=SIM_END)
    weeks = {c["week_start"] for c in checks}
    assert len(weeks) == 27 and len(checks) == 54
    assert [c for c in checks if not c["ok"] or c["diff"] != 0] == []


def test_27_weeks_at_the_frontier_after_a_full_backfill():
    checks = get("/api/weekly/verify", as_of="2026-09-30T23:59:59Z")  # the last tick of the replay
    assert len({c["week_start"] for c in checks}) == 27 and all(c["ok"] for c in checks)


def test_26_weeks_are_reported_the_day_before_the_data_ends():
    checks = get("/api/weekly/verify", as_of="2026-09-30T00:00:00Z")
    assert len({c["week_start"] for c in checks}) == 26 and all(c["ok"] for c in checks)


def test_corrected_series_reproduces_the_eda():
    pts = {p["week_start"]: p for p in get("/api/weekly", as_of=FINAL)["points"]}
    p = pts["2026-08-17"]
    assert (p["recomputed"]["created"], p["corrected"]["created"]) == (28, 38)
    assert (p["recomputed"]["worked"], p["corrected"]["worked"]) == (3, 4)
    assert len(pts) == 27
    for ws, created, worked, c1a, c5 in mock._W:  # the full EDA arrays
        q = pts[ws]
        assert (q["recomputed"]["created"], q["recomputed"]["worked"]) == (created, worked), ws
        assert (q["corrected"]["created"], q["corrected"]["worked"]) == (created + c1a, worked + c5), ws
        assert (q["reported"]["created"], q["reported"]["worked"]) == (created, worked), ws


def test_week_of_08_10_is_open_at_08_12_and_later_weeks_are_absent():
    at = get("/api/weekly", as_of="2026-08-12T00:00:00Z")["points"]
    fin = {p["week_start"]: p for p in get("/api/weekly", as_of=FINAL)["points"]}
    assert at[-1]["week_start"] == "2026-08-10" and at[-1]["status"] == "window_open"
    assert at[-1]["reported"] is None, "the week has not ended"
    assert all(p["week_start"] <= "2026-08-10" for p in at)
    assert at[-1]["recomputed"]["worked"] <= fin["2026-08-10"]["recomputed"]["worked"]
    assert at[-1]["recomputed"]["created"] < fin["2026-08-10"]["recomputed"]["created"], "week still filling"
    assert fin["2026-08-10"]["status"] == "final"


def test_as_of_never_leaks_the_future():
    t = "2026-07-15T12:00:00Z"
    pts = get("/api/weekly", as_of=t)["points"]
    assert max(p["week_start"] for p in pts) <= "2026-07-15"
    for p in pts:
        assert p["recomputed"]["worked"] <= p["recomputed"]["created"]
    rows = get("/api/weekly/2026-07-13/mqls", as_of=t, series="created")
    assert rows and all(r["mql_timestamp"] <= t.replace("Z", "+00:00") for r in rows)
    assert all(r["worked_at"] is None or r["worked_at"] <= t.replace("Z", "+00:00") for r in rows)


def test_drilldown_rows_add_up_to_the_bars():
    for as_of in ("2026-08-12T00:00:00Z", FINAL):
        for p in get("/api/weekly", as_of=as_of)["points"]:
            for series in ("created", "worked"):
                rows = get(f"/api/weekly/{p['week_start']}/mqls", as_of=as_of, series=series)
                assert len(rows) == p["recomputed"][series], (as_of, p["week_start"], series)
                if series == "worked":
                    assert all(r["worked"] and r["worked_at"] <= r["window_end"] for r in rows)


def test_drilldown_row_is_checkable_by_hand():
    r = get("/api/weekly/2026-08-17/mqls", as_of=FINAL, series="worked")[0]
    assert r["priority"] in ("P1", "P2") and r["changed_by"]
    assert r["mql_timestamp"] <= r["worked_at"] <= r["window_end"]


def _run_sql(conn, sql, as_of):  # noqa: F811
    q = sql.replace(":'as_of'", "%(as_of)s")
    return conn.execute(q, {"as_of": utc(as_of)}).fetchall()


@pytest.mark.parametrize(
    "as_of", ["2026-05-20T00:00:00Z", "2026-08-12T00:00:00Z", "2026-09-17T08:00:00Z", FINAL]
)
def test_published_sql_returns_what_the_api_returns(conn, as_of):  # noqa: F811
    from app.routers.weekly import DEFINITIONS, SQL_CORRECTED, SQL_RECOMPUTED, SQL_REPORTED

    pts = {date.fromisoformat(p["week_start"]): p for p in get("/api/weekly", as_of=as_of)["points"]}
    rec = {r["week_start"]: (r["created"], r["worked"]) for r in _run_sql(conn, SQL_RECOMPUTED, as_of)}
    cor = {r["week_start"]: (r["created"], r["worked"]) for r in _run_sql(conn, SQL_CORRECTED, as_of)}
    rep = {r["week_start"]: (r["created"], r["worked"]) for r in _run_sql(conn, SQL_REPORTED, as_of)}
    for w, p in pts.items():
        assert rec.get(w, (0, 0)) == (p["recomputed"]["created"], p["recomputed"]["worked"]), w
        assert cor.get(w, (0, 0)) == (p["corrected"]["created"], p["corrected"]["worked"]), w
        got = None if p["reported"] is None else (p["reported"]["created"], p["reported"]["worked"])
        assert rep.get(w) == got, w
    assert set(rec) <= set(pts) and set(rep) <= set(pts)
    d = get("/api/weekly", as_of=as_of)["definitions"]
    assert set(d) == {"reported", "recomputed", "corrected"}
    assert d == DEFINITIONS and SQL_RECOMPUTED in d["recomputed"]


def test_each_weekly_endpoint_answers_in_under_500_ms():
    paths = [
        ("/api/weekly", {"as_of": SIM_END}),
        ("/api/weekly/verify", {"as_of": SIM_END}),
        ("/api/weekly/2026-08-17/mqls", {"as_of": SIM_END, "series": "created"}),
        ("/api/weekly/2026-08-17/mqls", {"as_of": SIM_END, "series": "worked"}),
    ]
    for path, params in paths:
        client.get(path, params=params)  # warm the pool
        t0 = time.perf_counter()
        client.get(path, params=params)
        ms = (time.perf_counter() - t0) * 1000
        assert ms < 500, f"{path} took {ms:.0f} ms"
