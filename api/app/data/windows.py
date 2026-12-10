"""Response windows. Python port of `rc.add_bdays` (db/root_causes.sql); tested against the SQL on every MQL."""

from datetime import UTC, datetime, time, timedelta

from app.constants import P1_FORM_PREFIXES


def add_bdays(ts: datetime, n: int) -> datetime:
    """`add_bdays(ts: datetime, n: int) -> datetime`. n weekdays (Mon-Fri) after the date of `ts`, same time of day.

    A Saturday or Sunday start counts as the following Monday 00:00. Mirrors the SQL function: n must be >= 1
    (the SQL returns NULL for 0). Result is UTC.
    """
    if n < 1:
        raise ValueError("n must be >= 1")
    ts = ts.astimezone(UTC)
    day = ts.replace(hour=0, minute=0, second=0, microsecond=0)
    isodow = ts.isoweekday()
    t0 = day + timedelta(days=2) if isodow == 6 else day + timedelta(days=1) if isodow == 7 else ts
    d = t0.date()
    left = n
    while left:
        d += timedelta(days=1)
        if d.isoweekday() < 6:
            left -= 1
    return datetime.combine(d, time(0), tzinfo=UTC) + (
        t0 - t0.replace(hour=0, minute=0, second=0, microsecond=0)
    )


def response_window_end(priority: str, mql_ts: datetime) -> datetime:
    """`response_window_end(priority: 'P1'|'P2', mql_ts) -> datetime`. P1 = +24 hours, P2 = `add_bdays(ts, 5)`."""
    return mql_ts.astimezone(UTC) + timedelta(hours=24) if priority == "P1" else add_bdays(mql_ts, 5)


def priority_for_form(form_id: str | None) -> str:
    """`priority_for_form(form_id) -> 'P1'|'P2'`. Demo and partner forms are P1; everything else (and imports) P2."""
    return "P1" if form_id and form_id.startswith(P1_FORM_PREFIXES) else "P2"


def week_start(ts: datetime) -> datetime:
    """`week_start(ts) -> datetime`. Monday 00:00 UTC of the week containing `ts` (same as `date_trunc('week', ts)`)."""
    ts = ts.astimezone(UTC)
    return (ts - timedelta(days=ts.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
