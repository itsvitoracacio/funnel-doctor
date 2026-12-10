"""As-of data layer: each trap in app/asof.py is answered from history, never from the 'today' column."""

from datetime import UTC, datetime

from s1_db import conn, utc  # noqa: F401

from app.data import (
    account_ad_as_of,
    inputs_as_of,
    mql_status_as_of,
    mqls_as_of,
    never_mql_submissions_as_of,
    notifications_as_of,
    owner_as_of,
    team_active_as_of,
    territory_changes_as_of,
    worked_as_of,
)

END = datetime(2026, 12, 1, tzinfo=UTC)  # after every status change in the pull


def test_inputs_are_submissions_plus_imports_and_never_after_as_of(conn):  # noqa: F811
    allin = inputs_as_of(conn, END)
    assert len(allin) == 1110 + 77
    assert sum(i.item_type == "list_import" for i in allin) == 77
    assert sum(i.mql_id is not None for i in allin) == 1107
    t = utc("2026-07-01T12:00:00Z")
    early = inputs_as_of(conn, t)
    assert early and all(i.timestamp <= t for i in early)
    assert len(early) < len(allin)


def test_submission_has_no_mql_before_the_mql_exists(conn):  # noqa: F811
    row = conn.execute(
        "SELECT trigger_submission_id sid, mql_timestamp ts FROM mql_events WHERE trigger_submission_id IS NOT NULL LIMIT 1"
    ).fetchone()
    at = {i.item_id: i for i in inputs_as_of(conn, row["ts"])}
    assert at[row["sid"]].mql_id is not None


def test_status_as_of_equals_status_today_only_after_the_last_change(conn):  # noqa: F811
    today = {
        r["mql_id"]: r["status_today"]
        for r in conn.execute("SELECT mql_id, status_today FROM mql_events").fetchall()
    }
    assert mql_status_as_of(conn, END) == today
    mid = mql_status_as_of(conn, utc("2026-07-01T00:00:00Z"))
    assert mid and set(mid) < set(today)
    assert any(mid[k] != today[k] for k in mid), "some MQL changed after 2026-07-01"
    t = utc("2026-04-02T00:00:00Z")
    expected = {
        r["mql_id"]: r["new_status"]
        for r in conn.execute(
            """SELECT DISTINCT ON (mql_id) mql_id, new_status FROM mql_status_history
               WHERE changed_at <= %s ORDER BY mql_id, changed_at DESC, history_id DESC""",
            (t,),
        ).fetchall()
    }
    assert mql_status_as_of(conn, t) == expected


def test_status_as_of_a_known_change(conn):  # noqa: F811
    h = conn.execute(
        "SELECT mql_id, changed_at, new_status FROM mql_status_history WHERE new_status <> 'MQL' ORDER BY changed_at LIMIT 1"
    ).fetchone()
    from datetime import timedelta

    assert mql_status_as_of(conn, h["changed_at"] - timedelta(seconds=1), [h["mql_id"]])[h["mql_id"]] == "MQL"
    assert mql_status_as_of(conn, h["changed_at"], [h["mql_id"]])[h["mql_id"]] == h["new_status"]


def test_owner_as_of_uses_routing_log(conn):  # noqa: F811
    r = conn.execute(
        "SELECT mql_id, assigned_at, assigned_to FROM routing_log ORDER BY assigned_at LIMIT 1"
    ).fetchone()
    from datetime import timedelta

    assert owner_as_of(conn, r["assigned_at"] - timedelta(seconds=1), [r["mql_id"]]) == {}
    assert owner_as_of(conn, r["assigned_at"], [r["mql_id"]]) == {r["mql_id"]: r["assigned_to"]}
    final = owner_as_of(conn, END)
    assert len(final) == 1107


def test_team_active_flips_on_the_end_date(conn):  # noqa: F811
    assert team_active_as_of(conn, utc("2026-08-31T23:59:59Z"), ["AD-NA-02"]) == {"AD-NA-02": True}
    assert team_active_as_of(conn, utc("2026-09-01T00:00:00Z"), ["AD-NA-02"]) == {"AD-NA-02": False}
    today = {r["user_id"]: r["active"] for r in conn.execute("SELECT user_id, active FROM team").fetchall()}
    assert team_active_as_of(conn, END) == today
    assert all(team_active_as_of(conn, utc("2026-08-01T00:00:00Z")).values())  # nobody had left yet


def test_account_ad_as_of_undoes_future_territory_changes(conn):  # noqa: F811
    tc = conn.execute(
        "SELECT account_id, old_ad, new_ad FROM territory_changes ORDER BY account_id"
    ).fetchall()
    ids = [r["account_id"] for r in tc]
    before = account_ad_as_of(conn, utc("2026-08-31T00:00:00Z"), ids)
    after = account_ad_as_of(conn, utc("2026-09-01T00:00:00Z"), ids)
    today = {
        r["account_id"]: r["ad_owner"]
        for r in conn.execute("SELECT account_id, ad_owner FROM accounts").fetchall()
    }
    assert before == {r["account_id"]: r["old_ad"] for r in tc}
    assert after == {a: today[a] for a in ids}
    assert account_ad_as_of(conn, END) == today
    assert territory_changes_as_of(conn, utc("2026-08-31T00:00:00Z")) == []
    assert len(territory_changes_as_of(conn, utc("2026-09-01T00:00:00Z"))) == 30


def test_worked_as_of_never_reads_past_as_of_and_audit_matches_the_report(conn):  # noqa: F811
    t = utc("2026-08-12T00:00:00Z")
    now_ = worked_as_of(conn, t)
    assert all(w.worked_at <= t for w in now_.values() if w.worked)
    audit = worked_as_of(conn, None)
    assert sum(w.worked for w in audit.values()) == 347  # EDA M1: V2 business window
    assert sum(w.worked for w in now_.values()) <= sum(w.worked and w.mql_id in now_ for w in audit.values())
    assert all(audit[k].worked or not v.worked for k, v in now_.items()), (
        "worked as of implies worked finally"
    )


def test_worked_requires_the_change_inside_the_window(conn):  # noqa: F811
    w = worked_as_of(conn, END)
    outside = [k for k, v in w.items() if not v.worked and k in _changed_ids(conn)]
    assert len(outside) == 14, "the 14 'Converted' changes land 15-22 days after the window"


def _changed_ids(c):
    return {
        r["mql_id"]
        for r in c.execute(
            "SELECT DISTINCT mql_id FROM mql_status_history WHERE new_status <> 'MQL'"
        ).fetchall()
    }


def test_never_mql_counts_match_the_oracle(conn):  # noqa: F811
    assert len(never_mql_submissions_as_of(conn, END)) == 48
    assert len(never_mql_submissions_as_of(conn, END, None)) == 80
    assert all(
        s.timestamp <= utc("2026-08-20T00:00:00Z")
        for s in never_mql_submissions_as_of(conn, utc("2026-08-20T00:00:00Z"))
    )
    assert all(s.timestamp >= utc("2026-08-04T00:00:00Z") for s in never_mql_submissions_as_of(conn, END)), (
        "v2 forms start with the CMS migration"
    )


def test_notifications_known_at_sent_at(conn):  # noqa: F811
    r = conn.execute(
        "SELECT mql_id, sent_at FROM notifications_log WHERE delivered = false ORDER BY sent_at LIMIT 1"
    ).fetchone()
    from datetime import timedelta

    assert notifications_as_of(conn, r["sent_at"] - timedelta(seconds=1), [r["mql_id"]]) == {}
    n = notifications_as_of(conn, r["sent_at"], [r["mql_id"]])[r["mql_id"]]
    assert n.delivered is False and n.error == "channel_not_found"
    assert sum(not v.delivered for v in notifications_as_of(conn, END).values()) == 61


def test_mqls_as_of_counts(conn):  # noqa: F811
    assert len(mqls_as_of(conn, END)) == 1107
    assert mqls_as_of(conn, utc("2026-04-01T00:00:00Z")) == []
