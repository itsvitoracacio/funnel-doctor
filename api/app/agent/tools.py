"""Read-only lookups the diagnosing agent may run. Every query is clamped to the bundle's `as_of`.

The toolset is fixed and closed over `as_of`: the model passes filters, never a time, so it cannot see the future.
`team.active` and similar "today" columns are never read (see app/asof.py); activity is derived from `end_date`.
"""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date, datetime

import psycopg
from langchain_core.tools import BaseTool, StructuredTool

from app.db import connection

ROW_CAP = 20
ConnFactory = Callable[[], AbstractContextManager[psycopg.Connection]]


def _dump(rows: object) -> str:
    return json.dumps(rows, default=str)


def build_tools(as_of: datetime, conn_factory: ConnFactory = connection) -> list[BaseTool]:
    def q(sql: str, params: tuple) -> list[dict]:
        with conn_factory() as conn:
            return list(conn.execute(sql, params).fetchall())[:ROW_CAP]

    def team_member(user_id: str) -> str:
        """Look up one team member and whether they were still active at the time of the incident."""
        return _dump(
            q(
                "SELECT user_id, name, role, region, end_date, "
                "(end_date IS NULL OR end_date > %s::date) AS active_as_of "
                "FROM team WHERE user_id = %s",
                (as_of, user_id),
            )
        )

    def territory_changes(
        old_ad: str | None = None, new_ad: str | None = None, account_id: str | None = None
    ) -> str:
        """Territory changes already in force, optionally filtered by previous AD, new AD or account."""
        return _dump(
            q(
                "SELECT account_id, old_ad, new_ad, effective_date FROM territory_changes "
                "WHERE effective_date <= %s::date AND (%s::text IS NULL OR old_ad = %s) "
                "AND (%s::text IS NULL OR new_ad = %s) AND (%s::text IS NULL OR account_id = %s) "
                "ORDER BY effective_date, account_id",
                (as_of, old_ad, old_ad, new_ad, new_ad, account_id, account_id),
            )
        )

    def marketing_ops_changelog(since: date | None = None) -> str:
        """Marketing operations changelog entries up to now, optionally only those on or after `since`."""
        return _dump(
            q(
                "SELECT date, owner, change FROM marketing_ops_changelog "
                "WHERE date <= %s::date AND (%s::date IS NULL OR date >= %s) ORDER BY date",
                (as_of, since, since),
            )
        )

    def notifications_log(channel: str | None = None) -> str:
        """Alert delivery summary per channel and error: counts and first/last send time."""
        return _dump(
            q(
                "SELECT channel, delivered, error, count(*) AS n, min(sent_at) AS first_at, max(sent_at) AS last_at "
                "FROM notifications_log WHERE sent_at <= %s AND (%s::text IS NULL OR channel = %s) "
                "GROUP BY channel, delivered, error ORDER BY channel, delivered DESC",
                (as_of, channel, channel),
            )
        )

    def form_submissions(form_id: str | None = None) -> str:
        """Form submission volume per form: count and first/last submission time. Leave form_id empty to list every form,
        which shows whether a form replaced an earlier one (same name, one stops as the other starts)."""
        return _dump(
            q(
                'SELECT form_id, form_name, count(*) AS n, min("timestamp") AS first_at, max("timestamp") AS last_at '
                'FROM form_submissions WHERE "timestamp" <= %s AND (%s::text IS NULL OR form_id = %s) '
                'GROUP BY form_id, form_name ORDER BY min("timestamp")',
                (as_of, form_id, form_id),
            )
        )

    return [
        StructuredTool.from_function(f, name=f.__name__)
        for f in (
            team_member,
            territory_changes,
            marketing_ops_changelog,
            notifications_log,
            form_submissions,
        )
    ]
