/* M1 — weekly_report doesn't follow the stated rule.
Hypothesis: weekly_report doesn't follow the README rule (business vs calendar days, who counts).
Refuted if: the report equals the README rule (V2) in every week.
Output: variant with fewest differing weeks; list of weeks that differ.
Variants (worked = status moved off MQL within the window from mql_timestamp):
  V1  calendar window (P1 24h, P2 120h)
  V2  business window (P1 24h, P2 5 weekdays, same time of day; weekend start = Monday 00:00)
  V2b business window, date-based (P2 deadline = end of the 5th weekday after the MQL date)
  V3  V2, ignoring changes to Disqualified (in-window change to any status other than MQL/Disqualified)
  V4  status_today <> 'MQL', no window
  V5  V2, first change off MQL is by an AD ('ad')  [V5b: any in-window change by an AD]
Reconciles to: 1,107 MQLs, 27 report weeks.
*/
CREATE SCHEMA IF NOT EXISTS eda;
DROP TABLE IF EXISTS eda.m1_flags CASCADE;
CREATE TABLE eda.m1_flags AS
SELECT e.mql_id, date_trunc('week', e.mql_timestamp)::date AS wk, e.priority, e.mql_timestamp,
  e.mql_timestamp + CASE e.priority WHEN 'P1' THEN interval '24 hours' ELSE interval '120 hours' END AS end_cal,
  CASE e.priority WHEN 'P1' THEN e.mql_timestamp + interval '24 hours' ELSE eda.add_bdays(e.mql_timestamp, 5) END AS end_bus,
  CASE e.priority WHEN 'P1' THEN e.mql_timestamp + interval '24 hours'
       ELSE eda.add_bdays(date_trunc('day', e.mql_timestamp), 5) + interval '1 day' END AS end_bus_date,
  e.status_today
FROM mql_events e;

DROP VIEW IF EXISTS eda.m1_variants CASCADE;
CREATE VIEW eda.m1_variants AS
SELECT f.mql_id, f.wk,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_at <= f.end_cal)  AS v1,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_at <= f.end_bus)  AS v2,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_at <= f.end_bus_date) AS v2b,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status NOT IN ('MQL','Disqualified') AND h.changed_at <= f.end_bus) AS v3,
  f.status_today <> 'MQL' AS v4,
  COALESCE((SELECT c.changed_by='ad' AND c.changed_at <= f.end_bus FROM eda.first_change c WHERE c.mql_id=f.mql_id), false) AS v5,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_by='ad' AND h.changed_at <= f.end_bus) AS v5b
FROM eda.m1_flags f;

DROP VIEW IF EXISTS eda.m1_weekly CASCADE;
CREATE VIEW eda.m1_weekly AS
SELECT w.week_start, w.mqls_created AS rep_created, w.mqls_worked AS rep_worked, w.worked_pct AS rep_pct,
  count(v.mql_id) AS created,
  count(*) FILTER (WHERE v1) AS v1, count(*) FILTER (WHERE v2) AS v2, count(*) FILTER (WHERE v2b) AS v2b,
  count(*) FILTER (WHERE v3) AS v3, count(*) FILTER (WHERE v4) AS v4, count(*) FILTER (WHERE v5) AS v5,
  count(*) FILTER (WHERE v5b) AS v5b
FROM weekly_report w LEFT JOIN eda.m1_variants v ON v.wk = w.week_start
GROUP BY 1,2,3,4;

\echo '== reconciliation: MQLs, report weeks, created mismatches'
SELECT (SELECT count(*) FROM eda.m1_variants) AS mqls, count(*) AS weeks, sum((created<>rep_created)::int) AS created_mismatch_weeks,
       sum(created) AS created_sum, sum(rep_worked) AS report_worked_sum FROM eda.m1_weekly;

\echo '== per variant: weeks whose worked count differs from report, weeks whose worked_pct (1dp) differs, total worked, signed diff vs report'
SELECT variant, sum((cnt<>rep_worked)::int) AS weeks_diff_count,
       sum((round(100.0*cnt/NULLIF(created,0),1) <> rep_pct)::int) AS weeks_diff_pct,
       sum(cnt) AS total_worked, sum(cnt - rep_worked) AS net_diff,
       sum((cnt>rep_worked)::int) AS weeks_above, sum((cnt<rep_worked)::int) AS weeks_below
FROM eda.m1_weekly, LATERAL (VALUES ('V1 calendar',v1),('V2 business',v2),('V2b business date-based',v2b),
  ('V3 V2 excl Disqualified',v3),('V4 status_today',v4),('V5 first change by AD',v5),('V5b any AD change in window',v5b)) x(variant,cnt)
GROUP BY variant ORDER BY weeks_diff_count, variant;

\echo '== weekly detail (report vs variants)'
SELECT week_start, rep_created, created, rep_worked, v1, v2, v2b, v3, v4, v5, v5b FROM eda.m1_weekly ORDER BY 1;

\echo '== weeks differing from report, per variant (diff = variant - report)'
SELECT week_start, rep_worked, v1-rep_worked AS d_v1, v2-rep_worked AS d_v2, v2b-rep_worked AS d_v2b, v3-rep_worked AS d_v3,
       v4-rep_worked AS d_v4, v5-rep_worked AS d_v5, v5b-rep_worked AS d_v5b
FROM eda.m1_weekly ORDER BY 1;
