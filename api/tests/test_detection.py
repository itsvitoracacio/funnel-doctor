"""The detection tick, incidents and the two routers, against the local database (skips without one)."""

import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.constants import ORACLE_CAUSE_COUNTS, VALUE_PER_LEAD_USD
from app.engine import read
from app.engine.runner import run_tick
from app.main import app
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, iid, tick_days

SPECIFIC = ("1a", "2b", "3a")
END = eod(2026, 9, 30)


@pytest.fixture(scope="module")
def world():
    """Daily ticks (backfill, no delivery) from 2026-07-28 to the end of September, inside one transaction."""
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 7, 28), END)
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


@pytest.fixture
def client(world):
    return TestClient(app)


def specific(conn, as_of):
    return {i.incident_id: i for i in read.list_incidents(conn, as_of) if i.cause_id in SPECIFIC}


def test_incidents_open_when_the_brief_says(world):
    assert specific(world, eod(2026, 7, 30)) == {}
    assert iid(world, "1a", "frm_demo_v2") in specific(world, eod(2026, 8, 7))
    assert iid(world, "3a", "#mql-emea") not in specific(world, eod(2026, 8, 17))
    assert iid(world, "3a", "#mql-emea") in specific(world, eod(2026, 8, 19))
    assert not [i for i in specific(world, eod(2026, 8, 31)).values() if i.cause_id == "2b"]
    assert any(i.cause_id == "2b" for i in specific(world, eod(2026, 9, 2)).values())


def test_incidents_at_the_end_match_the_oracle(world):
    inc = specific(world, END)
    # one incident per root cause: both v2 forms, the three old ADs of the territory change, the channel
    assert sorted(inc) == sorted(
        {iid(world, "1a", "frm_demo_v2"), iid(world, "3a", "#mql-emea"), iid(world, "2b", "AD-NA-02")}
    )
    assert iid(world, "1a", "frm_contact_v2") == iid(world, "1a", "frm_demo_v2")
    assert {iid(world, "2b", a) for a in ("AD-NA-02", "AD-NA-03", "AD-APAC-02")} == {
        iid(world, "2b", "AD-NA-02")
    }
    for cause, n in ORACLE_CAUSE_COUNTS.items():
        assert sum(i.affected_count for i in inc.values() if i.cause_id == cause) == n
    assert all(i.status == "open" for i in inc.values())  # these causes never recover
    assert inc[iid(world, "3a", "#mql-emea")].value_at_stake_usd == 61 * VALUE_PER_LEAD_USD
    assert (
        inc[iid(world, "3a", "#mql-emea")].severity == "critical"
        and inc[iid(world, "1a", "frm_demo_v2")].severity == "critical"
    )
    assert {i.severity for i in inc.values() if i.cause_id == "2b"} == {"critical"}  # 28 leads, $956k


def test_severity_and_sla_follow_the_table(world):
    for i in read.list_incidents(world, END):
        hours = {"critical": (4, 24), "high": (24, 72), "medium": (72, 168)}[i.severity]
        assert (i.sla.ack_due_at - i.opened_at).total_seconds() == hours[0] * 3600
        assert (i.sla.resolve_due_at - i.opened_at).total_seconds() == hours[1] * 3600


def test_sla_breaches_are_recorded_once(world):
    d = read.incident_detail(world, iid(world, "3a", "#mql-emea"), END)
    kinds = [(e.kind, e.detail.get("which")) for e in d.timeline]
    assert kinds.count(("sla_breach", "ack")) == 1 and kinds.count(("sla_breach", "resolve")) == 1
    assert d.sla.ack_breached and d.sla.resolve_breached
    assert {"detected", "diagnosed"} <= {k for k, _ in kinds}


def test_time_travel_is_a_filter(world):
    early = read.incident_detail(world, iid(world, "3a", "#mql-emea"), eod(2026, 8, 19))
    late = read.incident_detail(world, iid(world, "3a", "#mql-emea"), END)
    assert 0 < early.affected_count < late.affected_count == 61
    assert all(e.at <= eod(2026, 8, 19) for e in early.timeline)
    assert read.incident_detail(world, iid(world, "3a", "#mql-emea"), eod(2026, 8, 10)) is None


def test_running_the_same_tick_twice_changes_nothing(world):
    tables = ("incidents", "incident_findings", "incident_events", "alert_deliveries", "diagnoses")

    def fingerprint():
        return {
            t: world.execute(
                f"SELECT count(*) n, md5(string_agg(x::text, '|' ORDER BY x::text)) h FROM {t} x"
            ).fetchone()
            for t in tables
        }

    before = fingerprint()
    for day in (eod(2026, 8, 19), eod(2026, 9, 2), END):
        r = run_tick(world, day, deliver=False, commit=False)
        assert (r.incidents_opened, r.incidents_resolved, r.alerts_sent) == (0, 0, 0)
    assert fingerprint() == before


# ---------------------------------------------------------------- routers
def test_events_list_is_fast_and_complete(client, world):
    t0 = time.perf_counter()
    r = client.get("/api/events", params={"as_of": END.isoformat(), "limit": 200})
    took = time.perf_counter() - t0
    assert r.status_code == 200 and took < 1.0, took
    body = r.json()
    assert body["total"] == 1187 and len(body["items"]) == 200
    assert body["items"][0]["timestamp"] >= body["items"][-1]["timestamp"]
    assert {i["verdict"] for i in body["items"]} <= {"healthy", "in_progress", "failed"}


@pytest.mark.parametrize("cause,n", sorted(ORACLE_CAUSE_COUNTS.items()))
def test_events_filter_by_cause(client, cause, n):
    r = client.get("/api/events", params={"as_of": END.isoformat(), "cause_id": cause, "limit": 200}).json()
    assert r["total"] == n
    assert all(i["verdict"] == "failed" for i in r["items"])
    assert all(i["incident_id"] for i in r["items"] if i["cause_id"] == cause)


def test_events_filters_and_search(client):
    base = {"as_of": END.isoformat(), "limit": 200}
    failed = client.get("/api/events", params={**base, "verdict": "failed"}).json()
    progress = client.get("/api/events", params={**base, "verdict": "in_progress"}).json()
    assert failed["total"] == 800 and progress["total"] == 12
    by_step = client.get("/api/events", params={**base, "step": "mql_created"}).json()
    assert by_step["total"] == 48 and {i["failed_step"] for i in by_step["items"]} == {"mql_created"}
    one = client.get("/api/events", params={**base, "q": by_step["items"][0]["item_id"]}).json()
    assert one["total"] == 1


def test_event_detail_explains_a_failure(client, world):
    first = client.get("/api/events", params={"as_of": END.isoformat(), "cause_id": "3a", "limit": 1}).json()[
        "items"
    ][0]
    d = client.get(f"/api/events/{first['item_id']}", params={"as_of": END.isoformat()}).json()
    steps = {s["step"]: s for s in d["steps_detail"]}
    assert [s["step"] for s in d["steps_detail"]] == list(d["steps"])
    assert steps["notified"]["status"] == "failed" and steps["notified"]["cause_id"] == "3a"
    assert "channel_not_found" in steps["notified"]["reason"] and steps["notified"]["lookups"]
    assert d["incident"]["incident_id"] == iid(world, "3a", "#mql-emea")
    # time travel: before the item existed it is not found
    assert (
        client.get(f"/api/events/{first['item_id']}", params={"as_of": "2026-04-02T00:00:00Z"}).status_code
        == 404
    )


def test_event_detail_of_a_never_mql_and_a_territory_miss(client):
    base = {"as_of": END.isoformat(), "limit": 1}
    a = client.get("/api/events", params={**base, "cause_id": "1a"}).json()["items"][0]
    da = client.get(f"/api/events/{a['item_id']}", params={"as_of": END.isoformat()}).json()
    assert da["mql_id"] is None and da["steps"]["routed"] == "skipped" and da["failed_step"] == "mql_created"
    b = client.get("/api/events", params={**base, "cause_id": "2b"}).json()["items"][0]
    db = client.get(f"/api/events/{b['item_id']}", params={"as_of": END.isoformat()}).json()
    routed = next(s for s in db["steps_detail"] if s["step"] == "routed")
    assert "territory change" in routed["reason"] and {"team", "territory_changes"} <= {
        x["source_table"] for x in routed["lookups"]
    }


def test_incident_endpoints(client, world):
    listing = client.get("/api/incidents", params={"as_of": END.isoformat()}).json()
    assert {i["incident_id"] for i in listing if i["cause_id"] in SPECIFIC} >= {
        iid(world, "3a", "#mql-emea"),
        iid(world, "2b", "AD-NA-02"),
    }
    d = client.get(
        f"/api/incidents/{iid(world, '1a', 'frm_demo_v2')}", params={"as_of": END.isoformat()}
    ).json()
    assert d["affected_count"] == 48 and 0 < len(d["sample_items"]) <= 10
    assert all(s["incident_id"] == d["incident_id"] for s in d["sample_items"])
    assert client.get("/api/incidents/INC-nope").status_code == 404
    assert client.get(
        "/api/incidents", params={"as_of": "2026-07-30T00:00:00Z", "status": "open"}
    ).json() == [] or all(
        i["cause_id"].startswith("generic")
        for i in client.get("/api/incidents", params={"as_of": "2026-07-30T00:00:00Z"}).json()
    )


def test_acknowledge_and_resolve(client, world):
    na02 = iid(world, "2b", "AD-NA-02")
    world.execute("UPDATE sim_state SET frontier = %s", (END,))
    a = client.post(f"/api/incidents/{na02}/acknowledge", json={"note": "on it"}).json()
    assert a["status"] == "acknowledged" and a["acknowledged_at"] == END.isoformat().replace("+00:00", "Z")
    again = client.post(f"/api/incidents/{na02}/acknowledge").json()
    assert again["acknowledged_at"] == a["acknowledged_at"]
    assert [e["kind"] for e in again["timeline"]].count("acknowledged") == 1
    before = client.get(f"/api/incidents/{na02}", params={"as_of": "2026-09-05T00:00:00Z"}).json()
    assert before["status"] == "open"  # the acknowledgement had not happened yet
    r = client.post(f"/api/incidents/{na02}/resolve").json()
    until = (END + timedelta(days=30)).isoformat().replace("+00:00", "Z")
    assert (r["status"], r["monitoring_until"]) == ("monitoring", until)  # a person's resolve starts 30 days
    assert client.get(f"/api/incidents/{na02}").json()["status"] == "monitoring"
    later = (END + timedelta(days=31)).isoformat()
    assert client.get(f"/api/incidents/{na02}", params={"as_of": later}).json()["status"] == "archived"
    assert client.post("/api/incidents/INC-nope/resolve").status_code == 404


def test_the_scaffold_mock_still_answers_without_a_database(monkeypatch):
    from app.config import get_settings

    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    try:
        c = TestClient(app)
        assert c.get("/api/incidents?as_of=2026-09-30T00:00:00Z").status_code == 200
        assert c.get("/api/events?as_of=2026-09-30T00:00:00Z").status_code == 200
    finally:
        get_settings.cache_clear()
        app.dependency_overrides.update(saved)


def test_naive_as_of_is_read_as_utc(client):
    a = client.get("/api/events", params={"as_of": "2026-08-07", "limit": 1}).json()["total"]
    b = client.get("/api/events", params={"as_of": "2026-08-07T00:00:00Z", "limit": 1}).json()["total"]
    assert a == b > 0
    assert datetime(2026, 8, 7, tzinfo=UTC)


def test_generic_cause_filter_matches_only_the_first_failed_step(client, world):
    r = client.get(
        "/api/events", params={"as_of": END.isoformat(), "cause_id": "generic:status_updated", "limit": 200}
    ).json()
    assert r["total"] > 0 and {i["cause_id"] for i in r["items"]} == {"generic:status_updated"}
    assert all(i["failed_step"] == "status_updated" for i in r["items"])
