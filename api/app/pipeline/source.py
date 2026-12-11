"""The only module of the pipeline that touches the source tables.

Loads everything needed to evaluate every input as of one virtual moment, following `app/asof.py`:
event rows are visible only when their timestamp is <= as_of; "today" columns (status_today, current_owner,
accounts.ad_owner, team.active, contacts.lifecycle_stage) never decide a step. Three are read for display only,
in the row's lookups: status_today (today's value), and the account owner as of as_of and as of the MQL date,
rebuilt from accounts.ad_owner with later territory changes undone.

When Session 1's as-of helpers (`app/data/`) merge, swap the queries here and keep `Snapshot` as it is.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import psycopg

from app.config import get_settings
from app.constants import FREEMAIL_DOMAINS, P1_FORM_PREFIXES

GRACE = timedelta(minutes=15)  # time the platform gets to react before a missing row counts as a failure
OUTAGE_LOOKBACK = timedelta(days=14)
OUTAGE_MIN_UNMATCHED = 3


@dataclass(frozen=True)
class Mql:
    mql_id: str
    contact_id: str
    ts: datetime
    form_id: str | None
    submission_id: str | None
    source: str
    priority: str
    status_today: str | None = None  # display only


@dataclass(frozen=True)
class Routing:
    assigned_at: datetime
    assigned_to: str
    assigned_by: str | None
    reason: str | None


@dataclass(frozen=True)
class Notification:
    sent_at: datetime
    channel: str
    recipient: str | None
    delivered: bool
    error: str | None


@dataclass(frozen=True)
class Worked:
    changed_at: datetime
    new_status: str
    changed_by_user: str | None


@dataclass(frozen=True)
class Activity:
    ts: datetime
    type: str | None
    user_id: str | None


@dataclass(frozen=True)
class Change:
    account_id: str
    old_ad: str
    new_ad: str
    effective: date


@dataclass(frozen=True)
class LiveCheck:
    """A check from the registry that is live at the snapshot's as_of (SPEC 12)."""

    check_id: str
    name: str
    template: str
    params: dict
    active_from: datetime
    step: str


@dataclass
class Item:
    item_id: str
    item_type: str  # form_submission | list_import
    ts: datetime
    contact_id: str
    email: str | None
    account_id: str | None
    account_name: str | None
    fit_tier: str | None
    customer_status: str | None
    form_id: str | None
    form_name: str | None
    mql: Mql | None
    first_name: str | None = None  # display only
    last_name: str | None = None
    source: str | None = None  # form_submissions.source; None for a list import

    @property
    def priority(self) -> str:
        if self.mql:
            return self.mql.priority
        return "P1" if (self.form_id or "").startswith(P1_FORM_PREFIXES) else "P2"


@dataclass
class Snapshot:
    as_of: datetime
    items: list[Item]
    routing: dict[str, Routing]
    notifications: dict[str, Notification]
    worked: dict[str, Worked]  # first move off MQL at or before as_of
    activity: dict[str, list[Activity]]  # by contact, sorted
    team_end: dict[str, date | None]  # user_id -> end_date (None = still active)
    changes: dict[str, list[Change]]  # territory changes with effective_date <= as_of, by account
    changelog: list[dict]
    mql_ts_by_form: dict[str, list[datetime]]  # sorted
    by_id: dict[str, Item] = field(default_factory=dict)
    mode: str = "seeded"  # DETECTION_MODE
    checks: list[LiveCheck] = field(default_factory=list)  # live at as_of, evaluated on every row
    _check_hits: dict = field(default_factory=dict)
    _outage: dict[str, dict] | None = None
    _freemail_stop: tuple[datetime | None] | None = None
    _traces: dict | None = None
    owner_now: dict[str, str | None] = field(
        default_factory=dict
    )  # account_id -> AD as of as_of (display only)

    def owner_on(self, account_id: str | None, day: date) -> str | None:
        """The account's AD on `day`: the owner as of as_of with every territory change after `day` undone."""
        if account_id is None:
            return None
        owner = self.owner_now.get(account_id)
        for c in sorted(self.changes.get(account_id, []), key=lambda c: c.effective, reverse=True):
            if c.effective > day:
                owner = c.old_ad
        return owner

    def __post_init__(self) -> None:
        self.by_id = {i.item_id: i for i in self.items}

    # ---- helpers used by the trace ----
    def activity_between(self, contact_id: str, start: datetime, end: datetime) -> list[Activity]:
        rows = self.activity.get(contact_id, [])
        keys = [a.ts for a in rows]
        return rows[bisect_left(keys, start) : bisect_right(keys, end)]

    def mqls_on_form_between(self, form_id: str, start: datetime, end: datetime) -> int:
        ts = self.mql_ts_by_form.get(form_id, [])
        return bisect_right(ts, end) - bisect_left(ts, start)

    def live_steps(self) -> set[str]:
        return {c.step for c in self.checks}

    def check_hits(self, check: LiveCheck) -> dict:
        """item_id -> Hit for the inputs the check flags in this snapshot (memoised)."""
        if check.check_id not in self._check_hits:
            from app.learning.catalog import run_check

            self._check_hits[check.check_id] = run_check(self, check.template, check.params)
        return self._check_hits[check.check_id]

    def freemail_stop(self) -> datetime | None:
        """Time of the last MQL created for a free-mail contact, as of this snapshot. Free-mail submissions after
        it are expected not to become MQLs (SPEC 1, outcome `excluded`). None while no free-mail MQL exists."""
        if self._freemail_stop is None:
            last = max(
                (
                    i.mql.ts
                    for i in self.items
                    if i.mql is not None and (i.email or "").split("@")[-1].lower() in FREEMAIL_DOMAINS
                ),
                default=None,
            )
            self._freemail_stop = (last,)
        return self._freemail_stop[0]

    def is_freemail_excluded(self, it: Item) -> bool:
        stop = self.freemail_stop()
        return (
            it.mql is None
            and it.item_type == "form_submission"
            and stop is not None
            and it.ts > stop
            and (it.email or "").split("@")[-1].lower() in FREEMAIL_DOMAINS
        )

    def outage(self) -> dict[str, dict]:
        """R-1a: submission_id -> evidence, for submissions with no MQL on a form that is in an outage.

        A form is in an outage when 3+ of its submissions have no MQL and the form created no MQL in the 14 days
        before each of them. Only submissions old enough to be judged (ts + grace <= as_of) count.
        """
        if self._outage is None:
            by_form: dict[str, list[Item]] = {}
            for it in self.items:
                if it.item_type == "form_submission" and it.mql is None and it.form_id:
                    if it.ts + GRACE <= self.as_of and not self.is_freemail_excluded(it):
                        by_form.setdefault(it.form_id, []).append(it)
            found: dict[str, dict] = {}
            for form_id, subs in by_form.items():
                dry = [
                    s for s in subs if self.mqls_on_form_between(form_id, s.ts - OUTAGE_LOOKBACK, s.ts) == 0
                ]
                if len(dry) >= OUTAGE_MIN_UNMATCHED:
                    for s in dry:
                        found[s.item_id] = {"form_id": form_id, "unmatched_on_form": len(dry)}
            self._outage = found
        return self._outage


def _utc(v: datetime | None) -> datetime | None:
    return v.astimezone(UTC) if v is not None else None


def load_snapshot(conn: psycopg.Connection, as_of: datetime) -> Snapshot:
    """Everything visible at `as_of`. Eight small queries; the tables hold ~1k rows each."""
    as_of = as_of.astimezone(UTC)
    q = conn.execute

    subs = q(
        """SELECT f.submission_id, f.contact_id, f."timestamp" AS ts, f.form_id, f.form_name, f.source,
                  c.first_name, c.last_name, c.email, c.account_id, a.account_name, a.fit_tier, a.customer_status
           FROM form_submissions f
           JOIN contacts c ON c.contact_id = f.contact_id
           LEFT JOIN accounts a ON a.account_id = c.account_id
           WHERE f."timestamp" <= %s""",
        (as_of,),
    ).fetchall()
    mqls = q(
        """SELECT e.mql_id, e.contact_id, e.mql_timestamp AS ts, e.trigger_form_id, e.trigger_submission_id,
                  e.source, e.priority, e.status_today,
                  c.first_name, c.last_name, c.email, c.account_id, a.account_name, a.fit_tier, a.customer_status
           FROM mql_events e
           JOIN contacts c ON c.contact_id = e.contact_id
           LEFT JOIN accounts a ON a.account_id = c.account_id
           WHERE e.mql_timestamp <= %s""",
        (as_of,),
    ).fetchall()

    mql_by_sub: dict[str, Mql] = {}
    imports: list[tuple[Mql, dict]] = []
    mql_ts_by_form: dict[str, list[datetime]] = {}
    for r in mqls:
        m = Mql(
            r["mql_id"],
            r["contact_id"],
            _utc(r["ts"]),
            r["trigger_form_id"],
            r["trigger_submission_id"],
            r["source"],
            r["priority"],
            r["status_today"],
        )
        if m.form_id:
            mql_ts_by_form.setdefault(m.form_id, []).append(m.ts)
        if m.submission_id:
            mql_by_sub[m.submission_id] = m
        else:
            imports.append((m, r))
    for v in mql_ts_by_form.values():
        v.sort()

    items: list[Item] = []
    for r in subs:
        items.append(
            Item(
                r["submission_id"],
                "form_submission",
                _utc(r["ts"]),
                r["contact_id"],
                r["email"],
                r["account_id"],
                r["account_name"],
                r["fit_tier"],
                r["customer_status"],
                r["form_id"],
                r["form_name"],
                mql_by_sub.get(r["submission_id"]),
                r["first_name"],
                r["last_name"],
                r["source"],
            )
        )
    for m, r in imports:
        items.append(
            Item(
                m.mql_id,
                "list_import",
                m.ts,
                m.contact_id,
                r["email"],
                r["account_id"],
                r["account_name"],
                r["fit_tier"],
                r["customer_status"],
                None,
                "List import",
                m,
                r["first_name"],
                r["last_name"],
            )
        )
    items.sort(key=lambda i: (i.ts, i.item_id))

    routing = {
        r["mql_id"]: Routing(_utc(r["assigned_at"]), r["assigned_to"], r["assigned_by"], r["reason"])
        for r in q(
            "SELECT mql_id, assigned_at, assigned_to, assigned_by, reason FROM routing_log WHERE assigned_at <= %s",
            (as_of,),
        )
    }
    notifications = {
        r["mql_id"]: Notification(
            _utc(r["sent_at"]), r["channel"], r["recipient"], r["delivered"], r["error"]
        )
        for r in q(
            "SELECT mql_id, channel, recipient, sent_at, delivered, error FROM notifications_log WHERE sent_at <= %s",
            (as_of,),
        )
    }
    worked = {
        r["mql_id"]: Worked(_utc(r["changed_at"]), r["new_status"], r["changed_by_user"])
        for r in q(
            """SELECT DISTINCT ON (mql_id) mql_id, changed_at, new_status, changed_by_user
               FROM mql_status_history WHERE new_status <> 'MQL' AND changed_at <= %s
               ORDER BY mql_id, changed_at""",
            (as_of,),
        )
    }
    activity: dict[str, list[Activity]] = {}
    for r in q(
        """SELECT contact_id, "timestamp" AS ts, type, user_id FROM ad_activity
           WHERE "timestamp" <= %s ORDER BY "timestamp" """,
        (as_of,),
    ):
        activity.setdefault(r["contact_id"], []).append(Activity(_utc(r["ts"]), r["type"], r["user_id"]))
    # team.active describes today: only end_date is read, and only compared with a past date.
    team_end = {r["user_id"]: r["end_date"] for r in q("SELECT user_id, end_date FROM team")}
    changes: dict[str, list[Change]] = {}
    for r in q(
        "SELECT account_id, old_ad, new_ad, effective_date FROM territory_changes WHERE effective_date <= %s",
        (as_of.date(),),
    ):
        changes.setdefault(r["account_id"], []).append(
            Change(r["account_id"], r["old_ad"], r["new_ad"], r["effective_date"])
        )
    # The owner at as_of: today's ad_owner with every change effective after as_of undone (newest first).
    owner_now = {r["account_id"]: r["ad_owner"] for r in q("SELECT account_id, ad_owner FROM accounts")}
    for r in q(
        "SELECT account_id, old_ad FROM territory_changes WHERE effective_date > %s ORDER BY effective_date DESC",
        (as_of.date(),),
    ):
        owner_now[r["account_id"]] = r["old_ad"]
    changelog = [
        {"date": r["date"].isoformat(), "owner": r["owner"], "change": r["change"]}
        for r in q(
            "SELECT date, owner, change FROM marketing_ops_changelog WHERE date <= %s ORDER BY date",
            (as_of.date(),),
        )
    ]
    from app.learning.catalog import TEMPLATES

    checks = [
        LiveCheck(
            r["check_id"],
            r["name"],
            r["template"],
            r["params"],
            _utc(r["active_from"]),
            TEMPLATES[r["template"]].step,
        )
        for r in q(
            "SELECT * FROM checks WHERE status = 'active' AND active_from <= %s ORDER BY check_id", (as_of,)
        )
    ]
    return Snapshot(
        as_of,
        items,
        routing,
        notifications,
        worked,
        activity,
        team_end,
        changes,
        changelog,
        mql_ts_by_form,
        mode=get_settings().detection_mode,
        checks=checks,
        owner_now=owner_now,
    )
