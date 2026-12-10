"""As-of data layer. Every function answers "what did the source tables say at `as_of`?" and nothing else.

Rules (see app/asof.py): an event row exists only if its timestamp is <= as_of; columns that describe *today*
(`mql_events.status_today`, `mql_events.current_owner`, `team.active`, `accounts.ad_owner`) are never read for a
past moment, they are rebuilt from history. `as_of` is a timezone-aware datetime; `conn` is a psycopg connection
with dict rows (see app/db.py). Optional `mql_ids` / `...ids` arguments narrow the result; None means all.
"""

from datetime import UTC, date, datetime

import psycopg

from app.data.models import (
    ChangelogEntry,
    InputItem,
    Mql,
    Notification,
    TerritoryChange,
    Worked,
)
from app.data.windows import priority_for_form, response_window_end

# Forms rebuilt by the 2026-08-04 CMS migration (cause 1a). Same list as rc_1a_v2_forms in db/root_causes.sql.
V2_FORM_IDS = ("frm_demo_v2", "frm_contact_v2")


def _utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC)


def _mql(r: dict) -> Mql:
    return Mql(
        mql_id=r["mql_id"],
        contact_id=r["contact_id"],
        mql_timestamp=r["mql_timestamp"],
        form_id=r["trigger_form_id"],
        submission_id=r["trigger_submission_id"],
        source=r["source"],
        priority=r["priority"],
        window_end=response_window_end(r["priority"], r["mql_timestamp"]),
    )


def mqls_as_of(conn: psycopg.Connection, as_of: datetime, mql_ids: list[str] | None = None) -> list[Mql]:
    """`mqls_as_of(conn, as_of, mql_ids=None) -> list[Mql]`. MQLs with mql_timestamp <= as_of, oldest first.

    `window_end` is computed with the Python port of rc.add_bdays (P1 +24h, P2 five weekdays).
    """
    rows = conn.execute(
        """SELECT mql_id, contact_id, mql_timestamp, trigger_form_id, trigger_submission_id, source, priority
           FROM mql_events
           WHERE mql_timestamp <= %(t)s AND (%(ids)s::text[] IS NULL OR mql_id = ANY(%(ids)s))
           ORDER BY mql_timestamp, mql_id""",
        {"t": _utc(as_of), "ids": mql_ids},
    ).fetchall()
    return [_mql(r) for r in rows]


def inputs_as_of(conn: psycopg.Connection, as_of: datetime) -> list[InputItem]:
    """`inputs_as_of(conn, as_of) -> list[InputItem]`. Every input the pipeline checks that exists at `as_of`.

    Inputs = all form submissions with timestamp <= as_of, plus list-import MQLs with mql_timestamp <= as_of.
    A submission carries `mql_id` when the MQL it triggered exists at as_of, else None (so None after the
    submission's window means "never became an MQL"). Oldest first.
    """
    rows = conn.execute(
        """SELECT s.submission_id AS item_id, 'form_submission' AS item_type, s."timestamp" AS ts,
                  s.contact_id, s.form_id, e.mql_id, e.priority
           FROM form_submissions s
           LEFT JOIN mql_events e ON e.trigger_submission_id = s.submission_id AND e.mql_timestamp <= %(t)s
           WHERE s."timestamp" <= %(t)s
           UNION ALL
           SELECT e.mql_id, 'list_import', e.mql_timestamp, e.contact_id, NULL, e.mql_id, e.priority
           FROM mql_events e
           WHERE e.source = 'list_import' AND e.mql_timestamp <= %(t)s
           ORDER BY ts, item_id""",
        {"t": _utc(as_of)},
    ).fetchall()
    return [
        InputItem(
            item_id=r["item_id"],
            item_type=r["item_type"],
            timestamp=r["ts"],
            contact_id=r["contact_id"],
            form_id=r["form_id"],
            mql_id=r["mql_id"],
            priority=r["priority"] or priority_for_form(r["form_id"]),
        )
        for r in rows
    ]


def mql_status_as_of(
    conn: psycopg.Connection, as_of: datetime, mql_ids: list[str] | None = None
) -> dict[str, str]:
    """`mql_status_as_of(conn, as_of, mql_ids=None) -> {mql_id: status}`.

    The last mql_status_history.new_status with changed_at <= as_of, for MQLs that exist at as_of. Never reads
    mql_events.status_today.
    """
    rows = conn.execute(
        """SELECT DISTINCT ON (h.mql_id) h.mql_id, h.new_status
           FROM mql_status_history h JOIN mql_events e USING (mql_id)
           WHERE h.changed_at <= %(t)s AND e.mql_timestamp <= %(t)s
             AND (%(ids)s::text[] IS NULL OR h.mql_id = ANY(%(ids)s))
           ORDER BY h.mql_id, h.changed_at DESC, h.history_id DESC""",
        {"t": _utc(as_of), "ids": mql_ids},
    ).fetchall()
    return {r["mql_id"]: r["new_status"] for r in rows}


def owner_as_of(
    conn: psycopg.Connection, as_of: datetime, mql_ids: list[str] | None = None
) -> dict[str, str]:
    """`owner_as_of(conn, as_of, mql_ids=None) -> {mql_id: user_id}`.

    The latest routing_log.assigned_to with assigned_at <= as_of. Never reads mql_events.current_owner. MQLs not yet
    routed at as_of are absent.
    """
    rows = conn.execute(
        """SELECT DISTINCT ON (mql_id) mql_id, assigned_to
           FROM routing_log
           WHERE assigned_at <= %(t)s AND (%(ids)s::text[] IS NULL OR mql_id = ANY(%(ids)s))
           ORDER BY mql_id, assigned_at DESC, routing_id DESC""",
        {"t": _utc(as_of), "ids": mql_ids},
    ).fetchall()
    return {r["mql_id"]: r["assigned_to"] for r in rows}


def worked_as_of(
    conn: psycopg.Connection,
    as_of: datetime | None,
    mql_ids: list[str] | None = None,
    *,
    mqls: list[Mql] | None = None,
) -> dict[str, Worked]:
    """`worked_as_of(conn, as_of, mql_ids=None, *, mqls=None) -> {mql_id: Worked}`.

    Worked = the status moved off 'MQL' at or before min(window_end, as_of). `worked_at` is that first change.
    `as_of=None` is the audit view: no upper bound on history, only the response window (used to compare against
    the team's final weekly_report). Pass `mqls` (from mqls_as_of) to skip the lookup. Covers every MQL that
    exists at as_of (every MQL when as_of is None).
    """
    if mqls is None:
        mqls = mqls_as_of(conn, as_of or datetime(9999, 1, 1, tzinfo=UTC), mql_ids)
    elif mql_ids is not None:
        keep = set(mql_ids)
        mqls = [m for m in mqls if m.mql_id in keep]
    ids = [m.mql_id for m in mqls]
    rows = conn.execute(
        """SELECT DISTINCT ON (mql_id) mql_id, changed_at, changed_by
           FROM mql_status_history
           WHERE new_status <> 'MQL' AND mql_id = ANY(%(ids)s)
             AND (%(t)s::timestamptz IS NULL OR changed_at <= %(t)s)
           ORDER BY mql_id, changed_at, history_id""",
        {"t": _utc(as_of) if as_of else None, "ids": ids},
    ).fetchall()
    first = {r["mql_id"]: r for r in rows}
    out: dict[str, Worked] = {}
    for m in mqls:
        r = first.get(m.mql_id)
        hit = r is not None and r["changed_at"] <= m.window_end
        out[m.mql_id] = Worked(
            mql_id=m.mql_id,
            window_end=m.window_end,
            worked=hit,
            worked_at=r["changed_at"] if hit else None,
            changed_by=r["changed_by"] if hit else None,
        )
    return out


def activity_as_of(
    conn: psycopg.Connection,
    as_of: datetime | None,
    mql_ids: list[str] | None = None,
    *,
    mqls: list[Mql] | None = None,
) -> dict[str, datetime]:
    """`activity_as_of(conn, as_of, mql_ids=None, *, mqls=None) -> {mql_id: first_activity_at}`.

    Seller activity logged on the MQL's OWN contact between mql_timestamp and min(window_end, as_of). Activity on
    another contact of the same account belongs to that contact's MQL. MQLs without such activity are absent.
    `as_of=None` is the audit view (window only).
    """
    if mqls is None:
        mqls = mqls_as_of(conn, as_of or datetime(9999, 1, 1, tzinfo=UTC), mql_ids)
    elif mql_ids is not None:
        keep = set(mql_ids)
        mqls = [m for m in mqls if m.mql_id in keep]
    contacts = list({m.contact_id for m in mqls})
    rows = conn.execute(
        """SELECT contact_id, "timestamp" AS ts FROM ad_activity
           WHERE contact_id = ANY(%(c)s) AND (%(t)s::timestamptz IS NULL OR "timestamp" <= %(t)s)
           ORDER BY contact_id, "timestamp" """,
        {"c": contacts, "t": _utc(as_of) if as_of else None},
    ).fetchall()
    by_contact: dict[str, list[datetime]] = {}
    for r in rows:
        by_contact.setdefault(r["contact_id"], []).append(r["ts"])
    out: dict[str, datetime] = {}
    for m in mqls:
        for ts in by_contact.get(m.contact_id, []):
            if m.mql_timestamp <= ts <= m.window_end:
                out[m.mql_id] = ts
                break
    return out


def never_mql_submissions_as_of(
    conn: psycopg.Connection, as_of: datetime, form_ids: tuple[str, ...] | None = V2_FORM_IDS
) -> list[InputItem]:
    """`never_mql_submissions_as_of(conn, as_of, form_ids=V2_FORM_IDS) -> list[InputItem]`.

    Form submissions with timestamp <= as_of that have no mql_events row. Default restricts to the v2 forms
    (cause 1a, 48 in total); pass `form_ids=None` for every form (80 in total).
    """
    rows = conn.execute(
        """SELECT s.submission_id, s."timestamp" AS ts, s.contact_id, s.form_id
           FROM form_submissions s
           WHERE s."timestamp" <= %(t)s AND NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.trigger_submission_id = s.submission_id)
             AND (%(f)s::text[] IS NULL OR s.form_id = ANY(%(f)s))
           ORDER BY s."timestamp", s.submission_id""",
        {"t": _utc(as_of), "f": list(form_ids) if form_ids else None},
    ).fetchall()
    return [
        InputItem(
            item_id=r["submission_id"],
            item_type="form_submission",
            timestamp=r["ts"],
            contact_id=r["contact_id"],
            form_id=r["form_id"],
            mql_id=None,
            priority=priority_for_form(r["form_id"]),
        )
        for r in rows
    ]


def team_active_as_of(
    conn: psycopg.Connection, as_of: datetime, user_ids: list[str] | None = None
) -> dict[str, bool]:
    """`team_active_as_of(conn, as_of, user_ids=None) -> {user_id: active}`.

    Active as of X = end_date IS NULL OR end_date > X::date (end_date is the first day gone). Never reads team.active.
    """
    rows = conn.execute(
        """SELECT user_id, (end_date IS NULL OR end_date > %(d)s) AS active FROM team
           WHERE %(ids)s::text[] IS NULL OR user_id = ANY(%(ids)s)""",
        {"d": _utc(as_of).date(), "ids": user_ids},
    ).fetchall()
    return {r["user_id"]: r["active"] for r in rows}


def territory_changes_as_of(conn: psycopg.Connection, as_of: datetime) -> list[TerritoryChange]:
    """`territory_changes_as_of(conn, as_of) -> list[TerritoryChange]`. Rows in force: effective_date <= as_of::date."""
    rows = conn.execute(
        """SELECT account_id, old_ad, new_ad, effective_date FROM territory_changes
           WHERE effective_date <= %s ORDER BY effective_date, account_id""",
        (_utc(as_of).date(),),
    ).fetchall()
    return [TerritoryChange(**r) for r in rows]


def account_ad_as_of(
    conn: psycopg.Connection, as_of: datetime, account_ids: list[str] | None = None
) -> dict[str, str | None]:
    """`account_ad_as_of(conn, as_of, account_ids=None) -> {account_id: ad_user_id or None}`.

    accounts.ad_owner is today's owner. The owner as of X is that value with every territory change whose
    effective_date > X::date undone (newest first, each restoring its old_ad). Accounts with no AD stay None.
    """
    d: date = _utc(as_of).date()
    owners = {
        r["account_id"]: r["ad_owner"]
        for r in conn.execute(
            """SELECT account_id, ad_owner FROM accounts
               WHERE %(ids)s::text[] IS NULL OR account_id = ANY(%(ids)s)""",
            {"ids": account_ids},
        ).fetchall()
    }
    future = conn.execute(
        """SELECT account_id, old_ad FROM territory_changes WHERE effective_date > %s
           ORDER BY effective_date DESC, account_id""",
        (d,),
    ).fetchall()
    for r in future:
        if r["account_id"] in owners:
            owners[r["account_id"]] = r["old_ad"]
    return owners


def notifications_as_of(
    conn: psycopg.Connection, as_of: datetime, mql_ids: list[str] | None = None
) -> dict[str, Notification]:
    """`notifications_as_of(conn, as_of, mql_ids=None) -> {mql_id: Notification}`.

    Rows with sent_at <= as_of. `delivered`/`error` are observable at sent_at, so they are safe to read as of.
    List imports have no row.
    """
    rows = conn.execute(
        """SELECT DISTINCT ON (mql_id) mql_id, channel, recipient, sent_at, delivered, error
           FROM notifications_log
           WHERE sent_at <= %(t)s AND (%(ids)s::text[] IS NULL OR mql_id = ANY(%(ids)s))
           ORDER BY mql_id, sent_at DESC, notification_id DESC""",
        {"t": _utc(as_of), "ids": mql_ids},
    ).fetchall()
    return {r["mql_id"]: Notification(**r) for r in rows}


def changelog_as_of(conn: psycopg.Connection, as_of: datetime) -> list[ChangelogEntry]:
    """`changelog_as_of(conn, as_of) -> list[ChangelogEntry]`. marketing_ops_changelog rows with date <= as_of::date."""
    rows = conn.execute(
        "SELECT date, owner, change FROM marketing_ops_changelog WHERE date <= %s ORDER BY date, change",
        (_utc(as_of).date(),),
    ).fetchall()
    return [ChangelogEntry(**r) for r in rows]
