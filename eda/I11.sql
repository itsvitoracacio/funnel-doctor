/* I11 — Notification.
Hypothesis: alerts were sent late and consumed the window.
Delay = notifications_log.sent_at - mql_timestamp (and - assigned_at). Window length = window_end_bus - mql_timestamp.
Refuted if: over 95% of alerts arrive within 10% of the window AND delay is flat over time.
Lateness cutoff for bucket 6 (recorded in results.md) is chosen from this distribution. Reconciles to 1,030 alerts. */
\echo '== delay distribution (minutes) overall'
SELECT count(*) n, round(min(d_min)::numeric,1) min_m, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d_min)::numeric,1) p50,
  round(percentile_cont(0.95) WITHIN GROUP (ORDER BY d_min)::numeric,1) p95, round(percentile_cont(0.99) WITHIN GROUP (ORDER BY d_min)::numeric,1) p99, round(max(d_min)::numeric,1) max_m
FROM (SELECT extract(epoch FROM alert_sent_at-mql_timestamp)/60 d_min FROM eda.mql_base WHERE alert_sent_at IS NOT NULL) x;
\echo '== delay from assignment (minutes)'
SELECT round(min(d)::numeric,1) min_m, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d)::numeric,1) p50, round(max(d)::numeric,1) max_m
FROM (SELECT extract(epoch FROM alert_sent_at-assigned_at)/60 d FROM eda.mql_base WHERE alert_sent_at IS NOT NULL) x;
\echo '== share of alerts arriving after 10% / 25% / 50% / 100% of the window (reconcile n=1,030)'
SELECT count(*) n,
  count(*) FILTER (WHERE alert_sent_at-mql_timestamp > 0.10*(window_end_bus-mql_timestamp)) gt_10pct,
  count(*) FILTER (WHERE alert_sent_at-mql_timestamp > 0.25*(window_end_bus-mql_timestamp)) gt_25pct,
  count(*) FILTER (WHERE alert_sent_at-mql_timestamp > 0.50*(window_end_bus-mql_timestamp)) gt_50pct,
  count(*) FILTER (WHERE alert_sent_at-mql_timestamp > (window_end_bus-mql_timestamp)) gt_100pct,
  count(*) FILTER (WHERE alert_sent_at > window_end_bus) after_window_end
FROM eda.mql_base WHERE alert_sent_at IS NOT NULL;
\echo '== by week: n, median delay (min), max delay (min)'
SELECT wk, count(*) n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) p50_min,
  round(max(extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) max_min
FROM eda.mql_base WHERE alert_sent_at IS NOT NULL GROUP BY 1 ORDER BY 1;
\echo '== by channel and period'
SELECT alert_channel, period, count(*) n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) p50_min,
  round(max(extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) max_min
FROM eda.mql_base WHERE alert_sent_at IS NOT NULL GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== worked rate by delay bucket (minutes)'
SELECT CASE WHEN d<=2 THEN '1: <=2' WHEN d<=5 THEN '2: 2-5' WHEN d<=15 THEN '3: 5-15' WHEN d<=60 THEN '4: 15-60' ELSE '5: >60' END bucket,
  count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM (SELECT *, extract(epoch FROM alert_sent_at-mql_timestamp)/60 d FROM eda.mql_base WHERE alert_sent_at IS NOT NULL) x GROUP BY 1 ORDER BY 1;
\echo '== delay by priority: p50, max (min)'
SELECT priority, count(*) n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) p50,
  round(max(extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) max_m
FROM eda.mql_base WHERE alert_sent_at IS NOT NULL GROUP BY 1;
