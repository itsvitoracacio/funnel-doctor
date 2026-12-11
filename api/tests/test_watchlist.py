"""The watchlist read side: visible from first_seen_at, status as of the asked moment."""

from datetime import UTC, date, datetime

from psycopg.types.json import Jsonb

from app.learning import watch
from tests.s2_support import connect

T = datetime(2026, 7, 1, tzinfo=UTC)


def _insert(conn):
    seg = {
        "conditions": [{"dimension": "fit_tier", "value": "D, none"}],
        "support": 9,
        "total": 9,
        "purity": 1.0,
        "starts_at": T.isoformat(),
        "chance_matches": 0,
        "where_text": "fit tier is D or none",
    }
    conn.execute(
        """INSERT INTO watch_items (id, target, segment_key, segment, where_clause, start_date, n_after, unworked_after,
               share_before, confidence, rationale, status, first_seen_at, last_checked_at, dismissed_at,
               dismissed_reason, disproved_by_item_id)
           VALUES ('WCH-999','sales','k-test',%s,'fit_tier IN (''D'')',%s,9,9,0.1,0.7,'why','dismissed',%s,%s,%s,'worked','SUB-1')""",
        (Jsonb(seg), date(2026, 7, 1), T, datetime(2026, 7, 9, tzinfo=UTC), datetime(2026, 7, 9, tzinfo=UTC)),
    )


def test_status_follows_the_clock():
    conn = connect()
    try:
        _insert(conn)
        assert watch.list_(conn, datetime(2026, 6, 30, tzinfo=UTC)) == []
        early = watch.list_(conn, datetime(2026, 7, 5, tzinfo=UTC))
        assert [i.status for i in early if i.id == "WCH-999"] == ["suspected"]
        late = [i for i in watch.list_(conn, datetime(2026, 7, 10, tzinfo=UTC)) if i.id == "WCH-999"][0]
        assert late.status == "dismissed" and late.disproved_by_item_id == "SUB-1"
        assert not watch.list_(conn, datetime(2026, 7, 10, tzinfo=UTC), "promoted")
    finally:
        conn.rollback()
        conn.close()
