/* I5 — Routing.
Hypothesis: MQLs go to ADs who left (NA-02, NA-03, APAC-02; end date 2026-09-01).
Flag: owner's team.end_date <= window end (business-day window), i.e. the owner is gone before the response window closes.
Refuted if: flagged MQLs are < 5% of unworked post-drop MQLs, OR their worked rate is not lower than control.
Control: MQLs owned by an active AD (no end_date), same MQL weeks as the flagged ones. Reconciles to 1,107. */
\echo '== flagged MQLs: owner, created, end_date, worked'
SELECT owner_at_mql, owner_end_date, count(*) n, sum(worked_bus::int) worked, min(mql_timestamp)::date first_mql, max(mql_timestamp)::date last_mql,
  count(*) FILTER (WHERE mql_timestamp::date >= owner_end_date) created_on_or_after_end,
  count(*) FILTER (WHERE mql_timestamp::date <  owner_end_date) created_before_end_window_crosses
FROM eda.mql_base WHERE owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus GROUP BY 1,2 ORDER BY 1;
\echo '== all MQLs owned by the three ADs, by whether created before / after end date'
SELECT owner_at_mql, mql_timestamp::date >= owner_end_date after_end, window_end_bus >= owner_end_date::timestamptz window_crosses_end,
  count(*) n, sum(worked_bus::int) worked
FROM eda.mql_base WHERE owner_end_date IS NOT NULL GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== flagged vs control (same weeks)'
WITH f AS (SELECT *, (owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus) flagged FROM eda.mql_base),
 wk AS (SELECT DISTINCT wk FROM f WHERE flagged)
SELECT CASE WHEN flagged THEN 'flagged' WHEN owner_role='AD' AND owner_end_date IS NULL THEN 'control: active AD' ELSE 'other' END grp,
  count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM f WHERE wk IN (SELECT wk FROM wk) GROUP BY 1 ORDER BY 1;
\echo '== same, control excluding other known failures (EMEA undelivered alerts, queue, customer accounts)'
WITH f AS (SELECT *, (owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus) flagged FROM eda.mql_base)
SELECT CASE WHEN flagged THEN 'flagged' ELSE 'control: clean active AD' END grp, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM f WHERE wk IN (SELECT wk FROM f WHERE flagged)
  AND (flagged OR (owner_role='AD' AND owner_end_date IS NULL AND alert_delivered AND customer_status IS DISTINCT FROM 'Customer'))
GROUP BY 1 ORDER BY 1;
\echo '== share of unworked post-drop MQLs that are flagged'
SELECT count(*) unworked_post, count(*) FILTER (WHERE owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus) flagged,
  round(100.0*count(*) FILTER (WHERE owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus)/count(*),1) pct
FROM eda.mql_base WHERE period='post-drop' AND NOT worked_bus;
\echo '== flagged count by week'
SELECT wk, count(*) flagged, sum(worked_bus::int) worked FROM eda.mql_base
WHERE owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus GROUP BY 1 ORDER BY 1;
\echo '== the three ADs before they left: worked rate pre-drop (do they work MQLs while active?)'
SELECT owner_at_mql, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE owner_end_date IS NOT NULL AND mql_timestamp::date < owner_end_date GROUP BY 1 ORDER BY 1;
\echo '== alerts to flagged owners: delivered? any change after window (status) by whom'
SELECT b.alert_delivered, b.alert_channel, count(*) n, count(*) FILTER (WHERE b.first_change_at IS NOT NULL) ever_changed
FROM eda.mql_base b WHERE owner_end_date IS NOT NULL AND owner_end_date::timestamptz <= window_end_bus GROUP BY 1,2 ORDER BY 1,2;
