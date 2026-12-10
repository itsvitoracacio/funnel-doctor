/* I4 — Creation.
Hypothesis: the ESP change (2026-04-14) altered newsletter MQLs.
Refuted if: neither the count nor the rate of newsletter MQLs moves outside weekly variation, 4 weeks before vs 4 weeks after 2026-04-14.
Limit: data starts 2026-04-01 so only ~2 weeks exist before the change. Reconciles to 270 newsletter MQLs overall. */
\echo '== weekly newsletter MQLs and worked, 2026-03-30 .. 2026-05-18'
SELECT wk, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE form_group='newsletter' AND wk<='2026-05-18' GROUP BY 1 ORDER BY 1;
\echo '== daily newsletter counts around the change (2026-04-01 .. 04-28)'
SELECT mql_timestamp::date d, count(*) n FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp::date BETWEEN '2026-04-01' AND '2026-04-28' GROUP BY 1 ORDER BY 1;
\echo '== before (<04-14) vs after (>=04-14, 4 weeks): total, per day, worked'
SELECT CASE WHEN mql_timestamp<'2026-04-14' THEN 'before' ELSE 'after' END side,
  min(mql_timestamp::date) first_day, max(mql_timestamp::date) last_day, count(*) n,
  round(count(*)::numeric/(max(mql_timestamp::date)-min(mql_timestamp::date)+1),2) per_day,
  sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp>='2026-04-01' AND mql_timestamp<'2026-05-12' GROUP BY 1 ORDER BY 1 DESC;
\echo '== newsletter weekly variation across stable period (2026-04-06 .. 06-29): mean, sd of weekly count and rate'
WITH w AS (SELECT wk, count(*) n, avg(worked_bus::int) r FROM eda.mql_base WHERE form_group='newsletter' AND wk BETWEEN '2026-04-06' AND '2026-06-29' GROUP BY 1)
SELECT round(avg(n),1) mean_n, round(stddev(n),1) sd_n, round(100*avg(r),1) mean_rate, round(100*stddev(r),1) sd_rate, count(*) weeks FROM w;
\echo '== newsletter campaign, source, page before vs after 04-14'
SELECT CASE WHEN b.mql_timestamp<'2026-04-14' THEN 'before' ELSE 'after' END side, fs.campaign_id, fs.source, fs.page, count(*)
FROM eda.mql_base b JOIN form_submissions fs ON fs.submission_id=b.trigger_submission_id
WHERE b.form_group='newsletter' AND b.mql_timestamp<'2026-05-12' GROUP BY 1,2,3,4 ORDER BY 1 DESC,5 DESC;
