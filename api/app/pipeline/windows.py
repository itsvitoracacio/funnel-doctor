"""Response windows. Port of `rc.add_bdays` in db/root_causes.sql (see also app/asof.py)."""

from datetime import datetime, time, timedelta

P1_WINDOW = timedelta(hours=24)
P2_BUSINESS_DAYS = 5


def add_bdays(ts: datetime, n: int) -> datetime:
    """`n` weekdays (Mon-Fri) after the date of `ts`, same time of day. A weekend start counts as Monday 00:00."""
    day = ts.replace(hour=0, minute=0, second=0, microsecond=0)
    if ts.isoweekday() == 6:
        start = day + timedelta(days=2)
    elif ts.isoweekday() == 7:
        start = day + timedelta(days=1)
    else:
        start = ts
    d = start.replace(hour=0, minute=0, second=0, microsecond=0)
    counted = 0
    while counted < n:
        d += timedelta(days=1)
        if d.isoweekday() < 6:
            counted += 1
    offset = start - start.replace(hour=0, minute=0, second=0, microsecond=0)
    return datetime.combine(d.date(), time(0), tzinfo=d.tzinfo) + offset


def window_end(mql_ts: datetime, priority: str) -> datetime:
    """P1 = 24 hours; P2 = 5 weekdays, same time of day."""
    return mql_ts + P1_WINDOW if priority == "P1" else add_bdays(mql_ts, P2_BUSINESS_DAYS)
