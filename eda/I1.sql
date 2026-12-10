/* I1 (reported jointly with I10) — Creation.
Hypothesis: the badge-scan list import floods the queue with leads that have no form intent.
Refuted if: imports' worked rate is within 5 pts of form MQLs in the same weeks, OR the post-08-17 step is unchanged when imports are excluded.
Reconciles to 1,107 MQLs (77 import + 1,030 form). */
\echo '== imports by day (count, worked)'
SELECT mql_timestamp::date d, count(*) n, sum(worked_bus::int) worked, min(priority) p_min, max(priority) p_max
FROM eda.mql_base WHERE source='list_import' GROUP BY 1 ORDER BY 1;
\echo '== import week vs form MQLs in the same week'
SELECT wk, CASE WHEN source='list_import' THEN 'import' ELSE 'form' END grp, count(*) n, sum(worked_bus::int) worked,
  round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE wk='2026-05-18' GROUP BY 1,2 ORDER BY 2;
\echo '== weekly worked %, all vs excluding imports (weeks 2026-05-11 .. 05-25 shown; full series below)'
SELECT wk, count(*) n_all, sum(worked_bus::int) w_all, round(100.0*avg(worked_bus::int),1) pct_all,
  count(*) FILTER (WHERE source<>'list_import') n_form, sum(worked_bus::int) FILTER (WHERE source<>'list_import') w_form,
  round(100.0*avg(worked_bus::int) FILTER (WHERE source<>'list_import'),1) pct_form
FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== period rates, all vs excluding imports (reconcile 875 / 232)'
SELECT period, count(*) n_all, round(100.0*avg(worked_bus::int),1) pct_all,
  count(*) FILTER (WHERE source<>'list_import') n_form, round(100.0*avg(worked_bus::int) FILTER (WHERE source<>'list_import'),1) pct_form
FROM eda.mql_base GROUP BY 1 ORDER BY 1 DESC;
\echo '== step excl imports: pre-drop minus post-drop pts'
WITH p AS (SELECT period, avg(worked_bus::int) a, avg(worked_bus::int) FILTER (WHERE source<>'list_import') f FROM eda.mql_base GROUP BY 1)
SELECT round(100*((SELECT a FROM p WHERE period='pre-drop')-(SELECT a FROM p WHERE period='post-drop')),1) step_all,
       round(100*((SELECT f FROM p WHERE period='pre-drop')-(SELECT f FROM p WHERE period='post-drop')),1) step_excl_imports;
\echo '== import profile: owner, account, country'
SELECT owner_at_mql='SYS-QUEUE' queue, account_id IS NOT NULL has_account, contact_country IS NOT NULL has_country, count(*)
FROM eda.mql_base WHERE source='list_import' GROUP BY 1,2,3 ORDER BY 4 DESC;
