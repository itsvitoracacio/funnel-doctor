"""Python port of rc.add_bdays: hand-checked cases, then equality with the SQL on every MQL and on random timestamps."""

import random
from datetime import UTC, datetime, timedelta

import pytest
from s1_db import conn, utc  # noqa: F401

from app.data import add_bdays, mqls_as_of, response_window_end, week_start


@pytest.mark.parametrize(
    ("start", "n", "expected"),
    [
        ("2026-08-12T10:30:00Z", 5, "2026-08-19T10:30:00Z"),  # Wed -> next Wed, same time
        ("2026-08-14T23:59:00Z", 5, "2026-08-21T23:59:00Z"),  # Fri -> next Fri
        (
            "2026-08-15T09:00:00Z",
            5,
            "2026-08-24T00:00:00Z",
        ),  # Sat counts as Mon 00:00; 5th weekday after is next Mon
        ("2026-08-16T22:00:00Z", 5, "2026-08-24T00:00:00Z"),  # Sun likewise
        ("2026-08-10T00:00:00Z", 1, "2026-08-11T00:00:00Z"),
        ("2026-08-14T08:00:00Z", 1, "2026-08-17T08:00:00Z"),  # Fri + 1 weekday = Mon
    ],
)
def test_add_bdays_cases(start, n, expected):
    assert add_bdays(utc(start), n) == utc(expected)


def test_add_bdays_rejects_zero():
    with pytest.raises(ValueError):
        add_bdays(utc("2026-08-12T00:00:00Z"), 0)


def test_p1_is_24_hours():
    assert response_window_end("P1", utc("2026-08-14T20:00:00Z")) == utc("2026-08-15T20:00:00Z")


def test_week_start_is_monday_utc():
    assert week_start(utc("2026-08-16T23:59:59Z")) == utc("2026-08-10T00:00:00Z")
    assert week_start(utc("2026-08-17T00:00:00Z")) == utc("2026-08-17T00:00:00Z")


def test_window_end_matches_sql_for_all_1107_mqls(conn):  # noqa: F811
    sql = {
        r["mql_id"]: r["we"]
        for r in conn.execute(
            """SELECT mql_id, CASE priority WHEN 'P1' THEN mql_timestamp + interval '24 hours'
                                            ELSE rc.add_bdays(mql_timestamp, 5) END AS we FROM mql_events"""
        ).fetchall()
    }
    mqls = mqls_as_of(conn, datetime(2027, 1, 1, tzinfo=UTC))
    assert len(mqls) == len(sql) == 1107
    assert [m.mql_id for m in mqls if m.window_end != sql[m.mql_id]] == []


def test_add_bdays_matches_sql_on_random_timestamps(conn):  # noqa: F811
    rnd = random.Random(7)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    stamps = [base + timedelta(seconds=rnd.randrange(0, 365 * 86400)) for _ in range(500)]
    for n in (1, 5, 8):
        rows = conn.execute(
            "SELECT t, rc.add_bdays(t, %s) AS s FROM unnest(%s::timestamptz[]) AS t", (n, stamps)
        ).fetchall()
        assert [r["t"] for r in rows if add_bdays(r["t"], n) != r["s"]] == []
