import json

import httpx

from app.delivery import service
from app.delivery.live import EmailNotifier, SlackNotifier
from tests.conftest import T0
from tests.fakes import FakeConn


def transports(slack_reply, email_reply):
    seen = {"slack": [], "email": []}

    def slack(req: httpx.Request):
        seen["slack"].append(json.loads(req.content))
        return slack_reply(req)

    def email(req: httpx.Request):
        seen["email"].append(json.loads(req.content))
        return email_reply(req)

    return (
        SlackNotifier(httpx.Client(transport=httpx.MockTransport(slack))),
        EmailNotifier(httpx.Client(transport=httpx.MockTransport(email))),
        seen,
    )


def slack_ok(ts):
    return lambda req: httpx.Response(200, json={"ok": True, "ts": ts})


def email_ok(req):
    return httpx.Response(200, json={"id": "em_1"})


def go_live(monkeypatch, settings, notifiers):
    settings(
        delivery_mode="live",
        slack_bot_token="xoxb-test",
        resend_api_key="re_test",
        alert_email_to="me@example.com",
    )
    monkeypatch.setattr(service, "get_notifiers", lambda: notifiers)


def test_slack_failure_still_emails_and_records_both(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(
        lambda r: httpx.Response(200, json={"ok": False, "error": "channel_not_found"}), email_ok
    )
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    out = service.dispatch(conn, incident, diagnosis, "opened", T0)
    assert [(d.channel, d.status) for d in out] == [("slack", "failed"), ("email", "sent")]
    assert out[0].error == "channel_not_found"
    assert len(seen["email"]) == 1
    assert [(r["channel"], r["status"]) for r in conn.deliveries] == [("slack", "failed"), ("email", "sent")]
    assert conn.deliveries[1]["external_ref"] == "em_1"


def test_slack_network_error_is_recorded_not_raised(monkeypatch, settings, incident, diagnosis):
    def boom(req):
        raise httpx.ConnectError("no route")

    slack, email, _ = transports(boom, email_ok)
    go_live(monkeypatch, settings, [slack, email])
    out = service.dispatch(FakeConn(), incident, diagnosis, "opened", T0)
    assert out[0].status == "failed" and "ConnectError" in out[0].error
    assert out[1].status == "sent"


def test_followup_is_threaded_under_the_first_message(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1700.001"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    service.dispatch(conn, incident, diagnosis, "opened", T0)
    service.dispatch(conn, incident, diagnosis, "sla_breach", T0.replace(day=20))
    assert "thread_ts" not in seen["slack"][0]
    assert seen["slack"][1]["thread_ts"] == "1700.001"
    assert "thread_ts" not in seen["email"][1]


def test_deliver_false_records_dry_run_and_sends_nothing(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    out = service.dispatch(conn, incident, diagnosis, "opened", T0, deliver=False)
    assert [d.status for d in out] == ["dry_run", "dry_run"]
    assert seen == {"slack": [], "email": []}
    # live delivery of the same moment is not blocked by the earlier dry-run rows
    out = service.dispatch(conn, incident, diagnosis, "opened", T0)
    assert [d.status for d in out] == ["sent", "sent"]


def test_dry_run_mode_default_sends_nothing(incident, diagnosis):
    conn = FakeConn()
    out = service.dispatch(conn, incident, diagnosis, "opened", T0)
    assert [d.status for d in out] == ["dry_run", "dry_run"]


def test_same_moment_is_not_alerted_twice(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    service.dispatch(conn, incident, diagnosis, "opened", T0)
    assert service.dispatch(conn, incident, diagnosis, "opened", T0) == []
    assert len(seen["slack"]) == 1 and len(conn.deliveries) == 2


def test_missing_keys_fail_cleanly(incident, diagnosis, settings):
    settings(delivery_mode="live")
    out = service.dispatch(FakeConn(), incident, diagnosis, "opened", T0)
    assert [d.status for d in out] == ["failed", "failed"]
    assert "SLACK_BOT_TOKEN" in out[0].error
