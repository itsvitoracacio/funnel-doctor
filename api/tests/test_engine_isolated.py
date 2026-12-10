"""Engine behaviour that needs a clean slate. Own module so its connections never wait on the backfill fixture."""

from app.engine.runner import run_tick
from tests.s2_support import connect, empty_state, eod, tick_days


def test_a_tick_from_scratch_is_idempotent_too():
    conn = connect()
    try:
        empty_state(conn)
        days = (eod(2026, 8, 7), eod(2026, 8, 8), eod(2026, 8, 19), eod(2026, 9, 2))
        first = [run_tick(conn, d, deliver=False, commit=False) for d in days]
        n = conn.execute(
            "SELECT (SELECT count(*) FROM incidents) i, (SELECT count(*) FROM incident_events) e"
        ).fetchone()
        second = [run_tick(conn, d, deliver=False, commit=False) for d in days]
        assert sum(r.incidents_opened for r in first) >= 3
        assert sum(r.incidents_opened for r in second) == 0
        assert (
            conn.execute(
                "SELECT (SELECT count(*) FROM incidents) i, (SELECT count(*) FROM incident_events) e"
            ).fetchone()
            == n
        )
    finally:
        conn.rollback()
        conn.close()


def test_a_manual_resolve_lets_a_new_episode_open():
    conn = connect()
    try:
        empty_state(conn)
        tick_days(conn, eod(2026, 8, 18), eod(2026, 8, 19))
        conn.execute("UPDATE incidents SET resolved_at = %s, resolution_kind = 'manual'", (eod(2026, 8, 19),))
        tick_days(conn, eod(2026, 8, 20), eod(2026, 8, 25))
        ids = sorted(
            r["incident_id"] for r in conn.execute("SELECT incident_id FROM incidents WHERE cause_id = '3a'")
        )
        assert ids == [
            "INC-3a-mql-emea",
            "INC-3a-mql-emea-2",
        ]  # new failures after the resolve are a new episode
    finally:
        conn.rollback()
        conn.close()
