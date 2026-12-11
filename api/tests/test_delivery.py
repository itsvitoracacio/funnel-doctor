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


def second_incident(incident):
    return incident.model_copy(
        update={"incident_id": "INC-generic-2", "title": "Another failure", "severity": "medium"}
    )


def test_two_p2_incidents_on_one_tick_are_one_slack_post_and_one_email(
    monkeypatch, settings, incident, diagnosis
):
    slack, email, seen = transports(slack_ok("1700.500"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    a, b = incident, second_incident(incident)
    out = service.dispatch_batch(conn, [(a, diagnosis), (b, diagnosis)], T0)
    assert len(seen["slack"]) == 1 and len(seen["email"]) == 1
    assert [(d.incident_id, d.channel, d.status) for d in out] == [
        (a.incident_id, "slack", "sent"),
        (b.incident_id, "slack", "sent"),
        (a.incident_id, "email", "sent"),
        (b.incident_id, "email", "sent"),
    ]
    assert {r["external_ref"] for r in conn.deliveries if r["channel"] == "slack"} == {"1700.500"}
    text = str(seen["slack"][0]["blocks"])
    assert a.title in text and b.title in text
    assert a.title in seen["email"][0]["text"] and b.title in seen["email"][0]["text"]


def test_batch_followups_thread_under_the_batch_message(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1700.500"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    a, b = incident, second_incident(incident)
    service.dispatch_batch(conn, [(a, diagnosis), (b, diagnosis)], T0)
    service.dispatch(conn, b, diagnosis, "sla_breach", T0.replace(day=21))
    assert seen["slack"][1]["thread_ts"] == "1700.500"


def test_batch_repeat_for_the_same_moment_returns_nothing(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    items = [(incident, diagnosis), (second_incident(incident), diagnosis)]
    service.dispatch_batch(conn, items, T0)
    assert service.dispatch_batch(conn, items, T0) == []
    assert len(seen["slack"]) == 1 and len(conn.deliveries) == 4


def test_batch_slack_failure_still_emails_and_records_each_incident(
    monkeypatch, settings, incident, diagnosis
):
    slack, email, seen = transports(
        lambda r: httpx.Response(200, json={"ok": False, "error": "channel_not_found"}), email_ok
    )
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    out = service.dispatch_batch(conn, [(incident, diagnosis), (second_incident(incident), diagnosis)], T0)
    assert [(d.channel, d.status) for d in out] == [("slack", "failed")] * 2 + [("email", "sent")] * 2
    assert len(seen["email"]) == 1


def test_batch_deliver_false_is_dry_run(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    out = service.dispatch_batch(
        FakeConn(), [(incident, diagnosis), (second_incident(incident), diagnosis)], T0, deliver=False
    )
    assert {d.status for d in out} == {"dry_run"} and len(out) == 4
    assert seen == {"slack": [], "email": []}


def test_two_p1_incidents_are_two_posts_and_two_emails(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    service.dispatch(conn, incident, diagnosis, "opened", T0)
    service.dispatch(conn, second_incident(incident), diagnosis, "opened", T0)
    assert len(seen["slack"]) == 2 and len(seen["email"]) == 2


def test_batch_of_one_and_empty(monkeypatch, settings, incident, diagnosis):
    slack, email, seen = transports(slack_ok("1.1"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    assert service.dispatch_batch(FakeConn(), [], T0) == []
    out = service.dispatch_batch(FakeConn(), [(incident, diagnosis)], T0)
    assert len(out) == 2 and seen["email"][0]["subject"].startswith(
        "[CRITICAL]"
    )  # the single-incident layout


def test_followup_says_what_changed_and_never_repeats_the_first_message(
    monkeypatch, settings, incident, diagnosis
):
    slack, email, seen = transports(slack_ok("1700.001"), email_ok)
    go_live(monkeypatch, settings, [slack, email])
    conn = FakeConn()
    first = incident.model_copy(update={"affected_count": 52})
    service.dispatch(conn, first, diagnosis, "opened", T0)
    later = incident.model_copy(
        update={
            "affected_count": 61,
            "sla": incident.sla.model_copy(update={"resolve_breached": True}),
        }
    )
    service.dispatch(conn, later, diagnosis, "sla_breach", T0.replace(day=T0.day + 4))
    text = seen["slack"][1]["text"]
    assert "SLA passed" in text and "61 findings now, was 52" in text and "Still open after 4 days" in text
    assert diagnosis.root_cause not in text and diagnosis.reason not in text
    assert diagnosis.root_cause not in seen["email"][1]["text"]


def test_resolved_followup_names_the_person_and_the_time(incident):
    from app.agent.compose import followup_lines

    done = incident.model_copy(
        update={
            "resolved_by": "Dana",
            "resolved_at": incident.opened_at.replace(day=incident.opened_at.day + 2),
            "affected_count": 7,
        }
    )
    lines = followup_lines(
        done, "resolved", {"affected_count": 5}, incident.opened_at.replace(day=incident.opened_at.day + 2)
    )
    assert lines[0] == "Resolved by Dana after 2 days." and lines[1].startswith("7 findings in all.")
