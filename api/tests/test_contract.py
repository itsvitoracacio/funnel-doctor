"""Contract smoke test: every endpoint answers and its body validates against its response model."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def backfilled():
    """Run the real engine over the whole window once, without delivering anything.

    This resets simulation state, so it only ever runs against a local or CI database.
    """
    if get_settings().app_env != "local":
        pytest.skip("contract test resets sim state; run it with APP_ENV=local")
    assert client.post("/api/sim/reset").status_code == 200
    r = client.post("/api/sim/advance", json={"to": "2026-10-01T00:00:00Z", "deliver": False})
    assert r.status_code == 200, r.text


AS_OF = "2026-09-30T00:00:00Z"


@pytest.mark.parametrize(
    "path",
    [
        "/api/health",
        "/api/sim",
        f"/api/events?as_of={AS_OF}",
        f"/api/incidents?as_of={AS_OF}",
        f"/api/weekly?as_of={AS_OF}",
        f"/api/weekly/verify?as_of={AS_OF}",
        "/api/weekly/2026-09-21/mqls",
        "/api/alerts",
        "/api/health/heartbeats",
        "/api/events/S01102?as_of=2026-09-30T23:59:59Z",
    ],
)
def test_get_ok(path):
    assert client.get(path).status_code == 200


def _inc_3a() -> str:
    rows = client.get(f"/api/incidents?as_of={AS_OF}").json()
    return next(r["incident_id"] for r in rows if r["cause_id"] == "3a")


def test_incident_detail_ok():
    assert client.get(f"/api/incidents/{_inc_3a()}?as_of={AS_OF}").status_code == 200


def test_time_travel_filters_incidents():
    specific = {"1a", "2b", "3a"}

    def causes(as_of):
        rows = client.get(f"/api/incidents?as_of={as_of}").json()
        return {r["cause_id"] for r in rows} & specific

    assert causes("2026-07-30T00:00:00Z") == set()
    assert causes("2026-09-30T23:59:59Z") == specific


def test_post_endpoints():
    assert client.post("/api/sim/advance", json={"to": AS_OF}).status_code == 200
    assert client.post("/api/health/deep").status_code == 200
    assert client.post(f"/api/incidents/{_inc_3a()}/acknowledge").status_code == 200


def test_stub_agent():
    from app import mock
    from app.agent.interface import get_alert_writer, get_diagnoser

    d = mock.incident_detail("INC-3a-mql-emea", datetime(2026, 9, 30, tzinfo=UTC))
    assert get_alert_writer().compose(d, d.diagnosis, "opened").subject.startswith("[CRITICAL]")
    assert get_diagnoser() is not None


def test_activity_series():
    body = client.get("/api/events/activity?as_of=2026-08-10T23:59:59Z").json()
    days = {d["day"]: d for d in body["days"]}
    assert len(days) == 183
    assert sum(d["healthy"] + d["in_progress"] + d["failed"] for d in days.values()) > 0
    assert (
        days["2026-09-15"]["healthy"] + days["2026-09-15"]["failed"] + days["2026-09-15"]["in_progress"] == 0
    )
    assert days["2026-08-07"]["incidents_opened"] == 1


def test_events_day_filter():
    rows = client.get("/api/events?as_of=2026-09-30T23:59:59Z&day=2026-08-07&limit=200").json()["items"]
    assert rows and all(r["timestamp"].startswith("2026-08-07") for r in rows)
