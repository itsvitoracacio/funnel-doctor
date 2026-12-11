"""Round 13: only the 30 monitoring days after a person's resolve make a breach; later findings are a new episode.

Its own file: two module-scoped fixtures that tick would wait on each other's advisory lock.
"""

import pytest

from tests.s2_support import connect, empty_state, eod, tick_days


@pytest.fixture(scope="module")
def after_window():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 8, 1), eod(2026, 9, 9))
    base = conn.execute("SELECT incident_id FROM incidents WHERE cause_id = '3a'").fetchone()["incident_id"]
    conn.execute(  # the monitoring days are over the moment the person resolves
        "UPDATE incidents SET resolved_at = %s, resolved_by = 'Maria', resolution_kind = 'manual',"
        " monitoring_until = %s WHERE incident_id = %s",
        (eod(2026, 9, 9), eod(2026, 9, 9), base),
    )
    tick_days(conn, eod(2026, 9, 10), eod(2026, 9, 30))
    yield conn, base
    conn.rollback()
    conn.close()


def test_a_finding_after_the_monitoring_days_is_a_new_incident_not_a_breach(after_window):
    conn, base = after_window
    rows = conn.execute("SELECT incident_id, kind FROM incidents WHERE cause_id = '3a' ORDER BY 1").fetchall()
    assert [r["incident_id"] for r in rows][0] == base and len(rows) == 2
    assert rows[1]["kind"] == "incident"
    assert not conn.execute("SELECT 1 FROM incidents WHERE kind = 'prevention_breach'").fetchall()
