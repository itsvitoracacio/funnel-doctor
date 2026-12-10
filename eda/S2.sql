/* S2 — Are unworked MQLs late or never touched?
Question: hours from mql_timestamp to first status change off MQL (through pull date 2026-10-08), bucketed vs the business window.
Lateness buckets (window = business-day window_end_bus; W = window length from mql_timestamp to window_end_bus):
  within window (<= W); late 1x-2x (W < t <= 2W); late >2x; never (no change through 2026-10-08).
Cutoff choice: 2x W as the second bucket edge (plan: "1x to 2x window; over 2x").
Reconciles to 1,107 MQLs per cut. Median lateness = median hours past window end among late MQLs.
*/
CREATE OR REPLACE VIEW eda.s2_lat AS
SELECT b.mql_id, b.priority, b.period, b.first_change_at, b.first_change_by, b.first_change_status,
  extract(epoch FROM (b.first_change_at - b.mql_timestamp))/3600 AS hrs_to_change,
  extract(epoch FROM (b.window_end_bus - b.mql_timestamp))/3600 AS w_hrs,
  extract(epoch FROM (b.first_change_at - b.window_end_bus))/3600 AS hrs_late,
  CASE WHEN b.first_change_at IS NULL THEN 'never'
       WHEN b.first_change_at <= b.window_end_bus THEN '1 within window'
       WHEN extract(epoch FROM (b.first_change_at - b.mql_timestamp)) <= 2*extract(epoch FROM (b.window_end_bus - b.mql_timestamp)) THEN '2 late 1x-2x'
       ELSE '3 late >2x' END AS bucket
FROM eda.mql_base b;

\echo '== S2a bucket by priority x period (all 1,107 = sum of n)'
SELECT priority, period, bucket, count(*) n,
  round(100.0*count(*)/sum(count(*)) OVER (PARTITION BY priority, period),1) pct
FROM eda.s2_lat GROUP BY 1,2,3 ORDER BY 1,2,3;

\echo '== S2b unworked MQLs only (760): share late vs never, by priority and period'
SELECT priority, period, count(*) unworked,
  count(*) FILTER (WHERE bucket='never') never, count(*) FILTER (WHERE bucket<>'never') late,
  round(100.0*count(*) FILTER (WHERE bucket<>'never')/count(*),1) pct_late,
  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY hrs_late) FILTER (WHERE bucket<>'never'))::numeric,1) med_hrs_late,
  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY hrs_late/24) FILTER (WHERE bucket<>'never'))::numeric,1) med_days_late
FROM eda.s2_lat WHERE bucket NOT LIKE '1%' GROUP BY ROLLUP (priority, period) ORDER BY 1,2;

\echo '== S2c late MQLs: who changed, to what, by period'
SELECT period, first_change_by, first_change_status, count(*) n,
  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY hrs_late/24))::numeric,1) med_days_late
FROM eda.s2_lat WHERE bucket LIKE '2%' OR bucket LIKE '3%' GROUP BY 1,2,3 ORDER BY 1,2,3;

\echo '== S2d late-MQL distribution: days past window end (percentiles)'
SELECT count(*) n, round(min(hrs_late/24)::numeric,1) min_d,
  round((percentile_cont(0.25) WITHIN GROUP (ORDER BY hrs_late/24))::numeric,1) p25,
  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY hrs_late/24))::numeric,1) p50,
  round((percentile_cont(0.75) WITHIN GROUP (ORDER BY hrs_late/24))::numeric,1) p75,
  round(max(hrs_late/24)::numeric,1) max_d
FROM eda.s2_lat WHERE bucket LIKE '2%' OR bucket LIKE '3%';
