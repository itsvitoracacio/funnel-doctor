"""OWNER: Session 1 (data). Weekly report: reported / recomputed / corrected series, verification, drill-down."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter

from app.data import mqls_as_of, weekly_rows, worked_as_of
from app.data.windows import week_start as monday_of
from app.db import Conn
from app.schemas import MqlRow, WeekCounts, WeeklyCheck, WeeklyPoint, WeeklyReport
from app.sim import resolve_as_of

router = APIRouter(prefix="/api/weekly", tags=["weekly"])

# Plain-language rule and the exact SQL for each series. SQL is psql-runnable: `SET timezone = 'UTC'; \set as_of '...'`
# (needs the rc schema from `scripts/db.sh oracle` for rc.add_bdays). tests/test_weekly.py runs these strings against
# the API output, so the definitions cannot drift from the numbers.
_MQL_WINDOWS = """m AS (
  SELECT e.mql_id, e.contact_id, e.mql_timestamp, date_trunc('week', e.mql_timestamp)::date AS week_start,
         CASE e.priority WHEN 'P1' THEN e.mql_timestamp + interval '24 hours'
                         ELSE rc.add_bdays(e.mql_timestamp, 5) END AS window_end
  FROM mql_events e WHERE e.mql_timestamp <= :'as_of'::timestamptz),
w AS (
  SELECT m.*, EXISTS (SELECT 1 FROM mql_status_history h
                      WHERE h.mql_id = m.mql_id AND h.new_status <> 'MQL'
                        AND h.changed_at <= LEAST(m.window_end, :'as_of'::timestamptz)) AS worked
  FROM m)"""

SQL_REPORTED = """SELECT w.week_start, w.mqls_created AS created, w.mqls_worked AS worked
FROM weekly_report w, sim_state s
WHERE LEAST(w.week_start::timestamptz + interval '7 days', s.sim_end - interval '1 second') <= :'as_of'::timestamptz
ORDER BY 1"""

SQL_RECOMPUTED = f"""WITH {_MQL_WINDOWS}
SELECT week_start, count(*) AS created, count(*) FILTER (WHERE worked) AS worked
FROM w GROUP BY 1 ORDER BY 1"""

SQL_CORRECTED = f"""WITH {_MQL_WINDOWS},
v2 AS (
  SELECT date_trunc('week', s."timestamp")::date AS week_start, count(*) AS n
  FROM form_submissions s
  WHERE s."timestamp" <= :'as_of'::timestamptz AND s.form_id IN ('frm_demo_v2', 'frm_contact_v2')
    AND NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.trigger_submission_id = s.submission_id)
  GROUP BY 1),
c5 AS (
  SELECT week_start, count(*) AS n FROM w
  WHERE NOT worked AND EXISTS (SELECT 1 FROM ad_activity x WHERE x.contact_id = w.contact_id
        AND x."timestamp" BETWEEN w.mql_timestamp AND LEAST(w.window_end, :'as_of'::timestamptz))
  GROUP BY 1)
SELECT w.week_start, count(*) + COALESCE(max(v2.n), 0) AS created,
       count(*) FILTER (WHERE w.worked) + COALESCE(max(c5.n), 0) AS worked
FROM w LEFT JOIN v2 USING (week_start) LEFT JOIN c5 USING (week_start)
GROUP BY w.week_start ORDER BY 1"""

DEFINITIONS: dict[str, str] = {
    "reported": (
        "The team's own weekly_report, shown only once the week has ended (the last week ends with the data, at 23:59:59 on the last day). "
        "Not recomputed.\n\n" + SQL_REPORTED
    ),
    "recomputed": (
        "created = MQLs whose mql_timestamp falls in the Monday-start week (UTC) and is at or before as_of. "
        "worked = those whose status moved off 'MQL' at or before min(window_end, as_of). Window: P1 = 24 hours; "
        "P2 = 5 weekdays (Mon-Fri), same time of day; a weekend start counts as Monday 00:00. A week is window_open "
        "while it has not ended or any of its MQLs is still inside its window, because worked can still rise.\n\n"
        + SQL_RECOMPUTED
    ),
    "corrected": (
        "recomputed, plus: in created, submissions on the v2 forms (frm_demo_v2, frm_contact_v2) that never became an "
        "MQL (cause 1a, counted in the week of the submission); in worked, MQLs with seller activity on their own "
        "contact inside the window but no status change (cause 5, counted in the week of the MQL).\n\n"
        + SQL_CORRECTED
    ),
}


def _counts(created: int, worked: int) -> WeekCounts:
    return WeekCounts(
        created=created, worked=worked, worked_pct=round(100 * worked / created, 1) if created else 0.0
    )


@router.get("", response_model=WeeklyReport)
def weekly(conn: Conn, as_of: datetime | None = None) -> WeeklyReport:
    t = resolve_as_of(conn, as_of)
    points = [
        WeeklyPoint(
            week_start=r.week_start.date(),
            status=r.status,
            reported=_counts(*r.reported) if r.reported else None,
            recomputed=_counts(r.created, r.worked),
            corrected=_counts(r.created + r.never_mql_v2, r.worked + r.work_logged),
        )
        for r in weekly_rows(conn, t)
    ]
    return WeeklyReport(as_of=t, points=points, definitions=DEFINITIONS)


@router.get("/verify", response_model=list[WeeklyCheck])
def verify(conn: Conn, as_of: datetime | None = None) -> list[WeeklyCheck]:
    # Reported vs recomputed for every week reported at as_of.
    #
    # The team's figures are final, so the recomputation is evaluated over each MQL's full response window (audit view),
    # not cut at as_of; weeks still window_open say so in `note`.
    t = resolve_as_of(conn, as_of)
    out = []
    for r in weekly_rows(conn, t, audit=True):
        if r.reported is None:
            continue
        note = (
            "response windows still open at as_of; compared on the full window"
            if r.status == "window_open"
            else None
        )
        for metric, reported, recomputed in (
            ("created", r.reported[0], r.created),
            ("worked", r.reported[1], r.worked),
        ):
            out.append(
                WeeklyCheck(
                    week_start=r.week_start.date(),
                    metric=metric,
                    reported=reported,
                    recomputed=recomputed,
                    diff=reported - recomputed,
                    ok=reported == recomputed,
                    note=note,
                )
            )
    return out


@router.get("/{week_start}/mqls", response_model=list[MqlRow])
def week_mqls(
    conn: Conn,
    week_start: date,
    series: Literal["created", "worked"] = "created",
    as_of: datetime | None = None,
) -> list[MqlRow]:
    # The MQLs behind a bar of the recomputed series, as of `as_of`. `created`: every MQL of the week;
    # `worked`: those worked as of. Corrected-series extras are not MQLs (a never-created MQL has no row; cause-5 MQLs
    # appear under `created` with worked=false).
    t = resolve_as_of(conn, as_of)
    start = monday_of(datetime.combine(week_start, time.min, tzinfo=UTC))
    end = start + timedelta(days=7)
    mqls = [m for m in mqls_as_of(conn, t) if start <= m.mql_timestamp < end]
    work = worked_as_of(conn, t, mqls=mqls)
    rows = []
    for m in mqls:
        w = work[m.mql_id]
        if series == "worked" and not w.worked:
            continue
        rows.append(
            MqlRow(
                mql_id=m.mql_id,
                mql_timestamp=m.mql_timestamp,
                contact_id=m.contact_id,
                form_id=m.form_id,
                priority=m.priority,
                window_end=m.window_end,
                worked=w.worked,
                worked_at=w.worked_at,
                changed_by=w.changed_by,
            )
        )
    return rows
