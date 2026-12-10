/* S4 — Is the drop in the numerator or the denominator?
Output: created and worked per week; mean per week pre-drop (20 wks) vs post-drop (7 wks) and % change; created split by source.
Counterfactual: post-drop rate if created had stayed at pre-drop mean (numerator-only vs denominator-only).
Reconciles: weekly created sums to 1,107; pre-drop 875 (20 weeks), post-drop 232 (7 weeks).
*/
\echo '== S4a per week: created (form / import), worked'
SELECT wk, period, count(*) created, count(*) FILTER (WHERE source='form') form, count(*) FILTER (WHERE source='list_import') import,
  sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) rate
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1;

\echo '== S4b mean per week by period (post-drop vs pre-drop; "ex 05-18" drops the Summit import week)'
WITH w AS (SELECT wk, period, count(*) created, count(*) FILTER (WHERE source='form') form, count(*) FILTER (WHERE source='list_import') import,
  sum(worked_bus::int) worked FROM eda.mql_base GROUP BY 1,2)
SELECT 'all weeks' basis, period, count(*) weeks, sum(created) created_tot, round(avg(created),1) created_wk, round(avg(form),1) form_wk, round(avg(import),1) import_wk,
  round(avg(worked),1) worked_wk, round(100.0*sum(worked)/sum(created),1) pooled_rate FROM w GROUP BY period
UNION ALL
SELECT 'ex 05-18', period, count(*), sum(created), round(avg(created),1), round(avg(form),1), round(avg(import),1), round(avg(worked),1), round(100.0*sum(worked)/sum(created),1)
FROM w WHERE wk<>'2026-05-18' GROUP BY period ORDER BY 1,2;

\echo '== S4c percentage change pre-drop -> post-drop (per-week means)'
WITH w AS (SELECT wk, period, count(*) created, count(*) FILTER (WHERE source='form') form, sum(worked_bus::int) worked FROM eda.mql_base GROUP BY 1,2),
m AS (SELECT period, avg(created) c, avg(form) f, avg(worked) wk_ FROM w WHERE period IN ('pre-drop','post-drop') GROUP BY 1),
m2 AS (SELECT period, avg(created) c FROM w WHERE wk<>'2026-05-18' AND period='pre-drop' GROUP BY 1)
SELECT 'created (all)' metric, round(100.0*((SELECT c FROM m WHERE period='post-drop')/(SELECT c FROM m WHERE period='pre-drop')-1),1) pct_change
UNION ALL SELECT 'created (ex 05-18 baseline)', round(100.0*((SELECT c FROM m WHERE period='post-drop')/(SELECT c FROM m2)-1),1)
UNION ALL SELECT 'created, form only', round(100.0*((SELECT f FROM m WHERE period='post-drop')/(SELECT f FROM m WHERE period='pre-drop')-1),1)
UNION ALL SELECT 'worked', round(100.0*((SELECT wk_ FROM m WHERE period='post-drop')/(SELECT wk_ FROM m WHERE period='pre-drop')-1),1);

\echo '== S4d decomposition of worked/week drop: created effect (rate held at pre-drop) vs rate effect (volume at post-drop)'
WITH w AS (SELECT period, count(DISTINCT wk) wks, count(*) n, sum(worked_bus::int) wk_n FROM eda.mql_base WHERE period IN ('pre-drop','post-drop') GROUP BY 1),
x AS (SELECT (SELECT n::numeric/wks FROM w WHERE period='pre-drop') c0, (SELECT n::numeric/wks FROM w WHERE period='post-drop') c1,
             (SELECT wk_n::numeric/n FROM w WHERE period='pre-drop') r0, (SELECT wk_n::numeric/n FROM w WHERE period='post-drop') r1)
SELECT round(c0*r0,1) AS worked_wk_base, round(c1*r1,1) AS worked_wk_post, round((c1-c0)*r0,1) AS volume_effect,
  round(c1*(r1-r0),1) AS rate_effect, round(c1*r0,1) AS worked_wk_if_rate_unchanged FROM x;
