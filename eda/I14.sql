/* I14 — Seller action.
Hypothesis: AD capacity: too many MQLs per AD.
Active AD-weeks: AD-days active in the week / 7, where an AD is active on every day before team.end_date (the end date is the first day gone).
Load = MQLs owned by real ADs (SYS-QUEUE excluded) per active AD per week. 16 ADs; 13 from 2026-09-01 (3 left).
Refuted if: MQLs per active AD per week did not increase from pre-drop to post-drop. Reconciles to 1,005 AD-owned MQLs (1,107 − 102 queue). */
CREATE OR REPLACE VIEW eda.i14_adweeks AS
SELECT w.wk, sum( (SELECT count(*) FROM generate_series(w.wk, w.wk+6, interval '1 day') d WHERE t.end_date IS NULL OR d::date < t.end_date) )/7.0 AS active_ads
FROM (SELECT DISTINCT wk FROM eda.mql_base) w CROSS JOIN team t WHERE t.role='AD' GROUP BY 1;
\echo '== weekly: MQLs created, AD-owned, active ADs, AD-owned per active AD, worked per active AD'
SELECT b.wk, count(*) mqls, count(*) FILTER (WHERE owner_role='AD') ad_owned, round(a.active_ads,2) active_ads,
  round(count(*) FILTER (WHERE owner_role='AD')/a.active_ads,2) per_ad, round(sum(worked_bus::int)/a.active_ads,2) worked_per_ad
FROM eda.mql_base b JOIN eda.i14_adweeks a USING (wk) GROUP BY b.wk, a.active_ads ORDER BY 1;
\echo '== pre-drop vs post-drop: mean per week (AD-owned incl. departed; excl. import MQLs as alternative)'
WITH w AS (SELECT b.wk, b.period, count(*) FILTER (WHERE owner_role='AD') ad_owned, count(*) FILTER (WHERE owner_role='AD' AND source<>'list_import') ad_owned_form,
  a.active_ads, sum(worked_bus::int) worked FROM eda.mql_base b JOIN eda.i14_adweeks a USING (wk) GROUP BY b.wk, b.period, a.active_ads)
SELECT period, count(*) weeks, round(avg(active_ads),2) avg_active_ads, round(avg(ad_owned),1) ad_owned_wk, round(avg(ad_owned/active_ads),2) per_ad_per_wk,
  round(avg(ad_owned_form/active_ads),2) per_ad_per_wk_excl_import, round(avg(worked/active_ads),2) worked_per_ad_wk
FROM w GROUP BY 1 ORDER BY 1 DESC;
\echo '== same, 2026-09-01+ weeks only (13 ADs)'
WITH w AS (SELECT b.wk, count(*) FILTER (WHERE owner_role='AD') ad_owned, a.active_ads FROM eda.mql_base b JOIN eda.i14_adweeks a USING (wk) WHERE b.wk>='2026-09-07' GROUP BY b.wk, a.active_ads)
SELECT count(*) weeks, round(avg(active_ads),2) ads, round(avg(ad_owned/active_ads),2) per_ad_per_wk FROM w;
\echo '== per AD: weekly MQLs assigned, worked, rate; pre-drop vs post-drop'
SELECT owner_at_mql ad, period, count(*) n, round(count(*)::numeric/CASE period WHEN 'pre-drop' THEN 20 ELSE 7 END,2) per_week, sum(worked_bus::int) worked,
  round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base WHERE owner_role='AD' GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== max weekly MQLs on any single AD, pre-drop vs post-drop'
SELECT period, max(c) max_weekly, round(avg(c),2) mean_weekly FROM (SELECT period, wk, owner_at_mql, count(*) c FROM eda.mql_base WHERE owner_role='AD' GROUP BY 1,2,3) x GROUP BY 1 ORDER BY 1 DESC;
\echo '== ad_activity rows per week by user role'
SELECT date_trunc('week', a."timestamp")::date wk, t.role, count(*) rows FROM ad_activity a JOIN team t USING (user_id) GROUP BY 1,2 ORDER BY 1,2;
\echo '== ad_activity rows: pre-drop vs post-drop weekly mean by role'
SELECT role, period, count(*) AS n_rows, round(count(*)::numeric/CASE period WHEN 'pre-drop' THEN 20 ELSE 7 END,2) per_week
FROM (SELECT t.role, eda.period(date_trunc('week', a."timestamp")::date) period FROM ad_activity a JOIN team t USING (user_id)
      WHERE a."timestamp" < '2026-10-01') x GROUP BY 1,2 ORDER BY 1,2 DESC;
