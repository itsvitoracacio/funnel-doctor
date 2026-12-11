"""Round 12: IncidentDetail.scope in seeded mode, from the incident's own findings."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, iid, tick_days

LAST = eod(2026, 10, 8)


@pytest.fixture(scope="module")
def full():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 4, 1), LAST)
    conn.execute("UPDATE sim_state SET frontier = %s", (LAST,))
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def scope_of(conn, incident_id):
    r = TestClient(app).get(f"/api/incidents/{incident_id}")
    assert r.status_code == 200
    return r.json()["scope"]


def conds(scope):
    return {(c["dimension"], c["value"]) for c in scope["conditions"]}


def test_1a_scope_names_the_v2_forms(full):
    s = scope_of(full, iid(full, "1a", "frm_demo_v2"))
    assert conds(s) == {("form_id", "frm_contact_v2, frm_demo_v2")}
    assert (s["support"], s["total"], s["purity"]) == (48, 48, 1.0)


def test_2b_scope_names_the_departed_owners(full):
    s = scope_of(full, iid(full, "2b", "AD-NA-02"))
    dims = {d for d, _ in conds(s)}
    assert dims & {"owner_inactive_at_assignment", "owner_is_old_ad", "account_has_territory_change"}
    assert {v for _, v in conds(s)} == {"true"}
    assert (s["support"], s["total"]) == (28, 28)


def test_3a_scope_names_the_channel(full):
    s = scope_of(full, iid(full, "3a", "#mql-emea"))
    assert conds(s) == {("notification_channel", "#mql-emea")}
    assert (s["support"], s["total"]) == (61, 61)


def test_scope_is_filtered_by_as_of(full):
    inc = iid(full, "3a", "#mql-emea")
    at = lambda d: TestClient(app).get(f"/api/incidents/{inc}", params={"as_of": d.isoformat()}).json()  # noqa: E731
    early, mid = at(eod(2026, 8, 20)), at(eod(2026, 9, 5))
    assert early["scope"] is None  # fewer than 15 findings: no cut yet
    assert mid["scope"] is not None and mid["scope"]["support"] == mid["affected_count"] < 61


def test_nothing_is_written(full):
    n = lambda t: full.execute(f"SELECT count(*) n FROM {t}").fetchone()["n"]  # noqa: E731
    before = (n("proposals"), n("checks"))
    scope_of(full, iid(full, "1a", "frm_demo_v2"))
    assert (n("proposals"), n("checks")) == before == (0, 0)


def test_learning_mode_leaves_scope_null(full, monkeypatch):
    monkeypatch.setattr(get_settings(), "detection_mode", "learning")
    assert scope_of(full, iid(full, "3a", "#mql-emea")) is None
