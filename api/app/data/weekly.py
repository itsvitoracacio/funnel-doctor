"""Weekly series from raw tables: recomputed, corrected, and the team's reported numbers. All as-of aware."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from app.data.models import Mql
from app.data.queries import activity_as_of, mqls_as_of, never_mql_submissions_as_of, worked_as_of
from app.data.windows import week_start

FAR_FUTURE = datetime(9999, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class WeekRow:
    week_start: datetime  # Monday 00:00 UTC
    status: str  # 'final' | 'window_open'
    reported: tuple[int, int] | None  # (created, worked) from weekly_report; None until the week has ended
    created: int  # recomputed
    worked: int  # recomputed
    never_mql_v2: int  # cause 1a submissions in this week (added to corrected created)
    work_logged: int  # cause 5 MQLs of this week (added to corrected worked)


def sim_end(conn: psycopg.Connection) -> datetime:
    return conn.execute("SELECT sim_end FROM sim_state WHERE id = 1").fetchone()["sim_end"]


def data_end(conn: psycopg.Connection) -> datetime:
    """The last moment of the replay (sim_end - 1 s = 23:59:59 of the last day): the final week ends here."""
    return sim_end(conn) - timedelta(seconds=1)


def weeks_as_of(conn: psycopg.Connection, as_of: datetime) -> list[datetime]:
    """Mondays from the first week of the replay up to the week containing min(as_of, sim_end), and no later than
    the week of the last MQL: the days after the data ends add no week."""
    start = conn.execute("SELECT sim_start FROM sim_state WHERE id = 1").fetchone()["sim_start"]
    last_mql = conn.execute("SELECT max(mql_timestamp) m FROM mql_events").fetchone()["m"]
    last = min(as_of, sim_end(conn) - timedelta(microseconds=1), last_mql or as_of)
    out, w = [], week_start(start)
    while w <= last:
        out.append(w)
        w += timedelta(days=7)
    return out


def weekly_rows(conn: psycopg.Connection, as_of: datetime, *, audit: bool = False) -> list[WeekRow]:
    """`weekly_rows(conn, as_of, *, audit=False) -> list[WeekRow]`, one per Monday-start week with week_start <= as_of.

    Normal view: created = MQLs with mql_timestamp in the week and <= as_of; worked = MQLs whose status moved off
    'MQL' at or before min(window_end, as_of). `audit=True` lifts the as_of cap on status changes (the response
    window alone bounds them), so the numbers are comparable with the team's final weekly_report.
    """
    as_of = as_of.astimezone(UTC)
    horizon = None if audit else as_of
    end = data_end(conn)
    mqls = mqls_as_of(conn, as_of)
    work = worked_as_of(conn, horizon, mqls=mqls)
    act = activity_as_of(conn, horizon, mqls=mqls)
    v2 = never_mql_submissions_as_of(conn, as_of)
    reported = {
        r["week_start"]: (r["mqls_created"], r["mqls_worked"])
        for r in conn.execute("SELECT week_start, mqls_created, mqls_worked FROM weekly_report").fetchall()
    }
    by_week: dict[datetime, list[Mql]] = {}
    for m in mqls:
        by_week.setdefault(week_start(m.mql_timestamp), []).append(m)
    v2_by_week: dict[datetime, int] = {}
    for s in v2:
        k = week_start(s.timestamp)
        v2_by_week[k] = v2_by_week.get(k, 0) + 1

    rows = []
    for w in weeks_as_of(conn, as_of):
        ms = by_week.get(w, [])
        ended = min(w + timedelta(days=7), end) <= as_of
        open_ = (not ended) or any(m.window_end > as_of for m in ms)
        rows.append(
            WeekRow(
                week_start=w,
                status="window_open" if open_ else "final",
                reported=reported.get(w.date()) if ended else None,
                created=len(ms),
                worked=sum(work[m.mql_id].worked for m in ms),
                never_mql_v2=v2_by_week.get(w, 0),
                work_logged=sum(1 for m in ms if m.mql_id in act and not work[m.mql_id].worked),
            )
        )
    return rows
