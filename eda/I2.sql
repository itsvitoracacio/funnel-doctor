/* I2 — Creation.
Hypothesis: low-intent MQLs (newsletter, webinar, gated) are worked less than hand-raisers.
Refuted if: group rates are within 5 pts of each other AND the mix did not shift between periods.
Reconciles to 1,107 (875 + 232) over 6 groups incl. list import. */
\echo '== worked rate by form group x period'
SELECT form_group, period, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== all periods, by group (share of MQLs)'
SELECT form_group, count(*) n, round(100.0*count(*)/sum(count(*)) OVER (),1) share, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base GROUP BY 1 ORDER BY 2 DESC;
\echo '== mix by period (share of period MQLs)'
SELECT period, form_group, count(*) n, round(100.0*count(*)/sum(count(*)) OVER (PARTITION BY period),1) share
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1 DESC, 2;
\echo '== by campaign x period'
SELECT coalesce(campaign_id,'(none)') campaign, period, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== same, excluding newsletter (open group effect of I19 removed): form group x period'
SELECT form_group, period, count(*) n, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE form_group<>'newsletter' AND source<>'list_import' GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== hand-raiser vs rest (form MQLs), by period'
SELECT period, form_group='hand-raiser' hand_raiser, count(*) n, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE source<>'list_import' GROUP BY 1,2 ORDER BY 1 DESC,2 DESC;
