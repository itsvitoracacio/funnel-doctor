/* healthy_leads — which healthy leads do ADs work, and what value do the opportunities carry?
Population: MQLs with no failure other than "work logged, status not updated" = attribution bucket 10 (no failure) plus bucket 9. 672 MQLs.
Worked (this analysis) = status moved off MQL inside the window (worked_bus) OR bucket 9 (activity logged in the window).
Opportunity link: opportunities of the MQL's contact created on or after the MQL date, tied to the contact's latest MQL on or before the opportunity date. Value = opportunities.amount.
Requires attribution.sql (eda.mql_attr) and 00_base.sql (eda.mql_base). Dimensions with fewer than 10 MQLs in a category are shown but excluded from the chi-square.
*/
SET timezone='UTC';
DROP TABLE IF EXISTS eda.healthy CASCADE;
CREATE TABLE eda.healthy AS
SELECT a.mql_id, a.period, a.priority, a.form_group, COALESCE(b.product_interest,'n/a') product_interest,
  (a.worked_bus OR a.bucket=9) AS worked, (a.bucket=9) AS logged_only,
  b.fit_tier, ac.segment, ac.employee_band, b.account_region AS region, c.seniority, c."function" AS fn,
  b.owner_role, b.owner_at_mql AS owner, b.routing_reason, b.contact_country,
  to_char(b.mql_timestamp,'Dy') dow, CASE WHEN extract(hour FROM b.mql_timestamp) BETWEEN 8 AND 15 THEN 'UTC 08-15' WHEN extract(hour FROM b.mql_timestamp) BETWEEN 16 AND 23 THEN 'UTC 16-23' ELSE 'UTC 00-07' END tod,
  b.contact_id, b.mql_timestamp::date mql_date, b.trigger_form_id, b.status_today, a.worked_bus AS status_moved, b.campaign_id
FROM eda.mql_attr a JOIN eda.mql_base b USING (mql_id) JOIN contacts c ON c.contact_id=b.contact_id LEFT JOIN accounts ac ON ac.account_id=b.account_id
WHERE a.bucket IN (9,10);
DROP TABLE IF EXISTS eda.healthy_opp CASCADE;
CREATE TABLE eda.healthy_opp AS
WITH link AS (SELECT o.opp_id, o.amount, o.type, o.product, o.stage, o.created_date, m.mql_id,
  row_number() OVER (PARTITION BY o.opp_id ORDER BY m.mql_timestamp DESC) rn
  FROM opportunities o JOIN mql_events m ON m.contact_id=o.contact_id AND m.mql_timestamp::date<=o.created_date)
SELECT l.*, h.worked, h.period FROM link l JOIN eda.healthy h USING (mql_id) WHERE rn=1;

\echo '== population: MQLs, worked, rate, by period'
SELECT period, count(*) mqls, count(*) FILTER (WHERE worked) worked, count(*) FILTER (WHERE logged_only) of_which_logged_only,
  round(100.0*count(*) FILTER (WHERE worked)/count(*),1) worked_pct FROM eda.healthy GROUP BY ROLLUP(period) ORDER BY 1 DESC NULLS FIRST;
\echo '== opportunities linked to the population: worked vs unworked'
SELECT worked, count(*) opps, sum(amount) total, round(avg(amount)) avg_amt, min(amount), max(amount) FROM eda.healthy_opp GROUP BY 1;

DROP TABLE IF EXISTS eda.healthy_long CASCADE;
CREATE TABLE eda.healthy_long AS
SELECT h.mql_id, h.period, h.worked, v.dim, v.val FROM eda.healthy h CROSS JOIN LATERAL (VALUES
  ('priority',h.priority),('form_group',h.form_group),('product_interest',h.product_interest),
  ('fit_tier',COALESCE(h.fit_tier,'(not scored)')),('segment',COALESCE(h.segment,'(unknown)')),
  ('employee_band',COALESCE(h.employee_band,'(unknown)')),('region',COALESCE(h.region,'(unknown)')),('trigger_form',COALESCE(h.trigger_form_id,'(list import)')),
  ('seniority',COALESCE(h.seniority,'(unknown)')),('function',COALESCE(h.fn,'(unknown)')),
  ('owner (AD)',h.owner),('routing_reason',COALESCE(h.routing_reason,'(none)')),
  ('day_of_week',h.dow),('time_of_day_utc',h.tod),('month',to_char(h.mql_date,'YYYY-MM'))) v(dim,val);

CREATE TEMP TABLE crit(df int, c numeric);
INSERT INTO crit VALUES (1,3.84),(2,5.99),(3,7.81),(4,9.49),(5,11.07),(6,12.59),(7,14.07),(8,15.51),(9,16.92),(10,18.31),(11,19.68),(12,21.03),(13,22.36),(14,23.68),(15,25.00),(16,26.30),(17,27.59),(18,28.87),(19,30.14),(20,31.41),(25,37.65),(30,43.77);

\echo '== which dimensions separate worked from unworked: chi-square (2 x k, categories with n>=10), 5% critical value, Cramer V. Whole window, then MQLs before and from 2026-07-01 (the break in the weekly worked rate).'
WITH scopes(scope) AS (VALUES ('whole window'),('MQLs Apr-Jun'),('MQLs Jul-Sep')),
c AS (SELECT s.scope, l.dim, l.val, count(*) n, count(*) FILTER (WHERE l.worked) w
  FROM scopes s JOIN eda.healthy_long l ON true JOIN eda.healthy h USING (mql_id) WHERE s.scope='whole window' OR (s.scope='MQLs Apr-Jun' AND h.mql_date<'2026-07-01') OR (s.scope='MQLs Jul-Sep' AND h.mql_date>='2026-07-01') GROUP BY 1,2,3 HAVING count(*)>=10),
t AS (SELECT scope, dim, sum(n) N, sum(w) W, count(*) k FROM c GROUP BY 1,2),
x AS (SELECT c.scope, c.dim, t.N, t.k,
  sum(power(c.w - c.n*t.W::numeric/t.N,2)/(c.n*t.W::numeric/t.N) + power((c.n-c.w) - c.n*(t.N-t.W)::numeric/t.N,2)/(c.n*(t.N-t.W)::numeric/t.N)) chi2
  FROM c JOIN t USING (scope,dim) GROUP BY 1,2,3,4)
SELECT scope, dim, k categories, N mqls, round(chi2,1) chi2, (SELECT c FROM crit WHERE df>=k-1 ORDER BY df LIMIT 1) crit_5pct,
  round(sqrt(chi2/N),3) cramers_v, CASE WHEN chi2 > (SELECT c FROM crit WHERE df>=k-1 ORDER BY df LIMIT 1) THEN 'yes' ELSE 'no' END separates
FROM x ORDER BY scope DESC, chi2/(SELECT c FROM crit WHERE df>=k-1 ORDER BY df LIMIT 1) DESC;

\echo '== worked rate by category (whole window, and pre-drop only); all dimensions'
SELECT dim, val, count(*) n, count(*) FILTER (WHERE worked) worked, round(100.0*avg(worked::int),1) pct,
  count(*) FILTER (WHERE period='pre-drop') n_pre, round(100.0*avg(worked::int) FILTER (WHERE period='pre-drop'),1) pct_pre
FROM eda.healthy_long GROUP BY 1,2 ORDER BY 1, pct DESC;

\echo '== does fit tier D / no account simply mean newsletter? form group x fit tier (n, worked %)'
SELECT form_group, COALESCE(fit_tier,'(not scored)') fit_tier, count(*) n, round(100.0*avg(worked::int),1) pct
FROM eda.healthy GROUP BY 1,2 ORDER BY 1,2;
\echo '== same cut, pre-drop only, fit tier D / no account vs A-C by form group'
SELECT form_group, (COALESCE(fit_tier,'none') IN ('D','none')) AS tier_d_or_none, count(*) n, round(100.0*avg(worked::int),1) pct
FROM eda.healthy WHERE period='pre-drop' GROUP BY 1,2 ORDER BY 1,2;
\echo '== worked rate by week (healthy leads only)'
SELECT date_trunc('week',mql_date)::date wk, count(*) n, round(100.0*avg(worked::int),1) pct FROM eda.healthy GROUP BY 1 ORDER BY 1;

\echo '== opportunities: value by category (opportunities from worked healthy leads; 2 come from unworked). n_opps is small: read with care'
SELECT l.dim, l.val, count(*) mqls, count(o.opp_id) opps, COALESCE(sum(o.amount),0) value,
  round(avg(o.amount)) avg_opp, percentile_cont(0.5) WITHIN GROUP (ORDER BY o.amount) median_opp,
  round(100.0*count(o.opp_id)/count(*),1) opps_per_100_mqls, round(COALESCE(sum(o.amount),0)/count(*)) value_per_mql
FROM eda.healthy_long l LEFT JOIN eda.healthy_opp o USING (mql_id)
GROUP BY 1,2 ORDER BY 1, value DESC;
\echo '== opportunity type and stage among linked opportunities'
SELECT type, stage, count(*) opps, sum(amount) value, round(avg(amount)) avg_opp FROM eda.healthy_opp GROUP BY 1,2 ORDER BY 1,2;
\echo '== opportunity rate per worked lead, by worked kind (status moved vs logged only), and unworked'
SELECT CASE WHEN h.logged_only THEN 'logged only' WHEN h.worked THEN 'status moved' ELSE 'unworked' END kind, count(DISTINCT h.mql_id) mqls,
  count(o.opp_id) opps, COALESCE(sum(o.amount),0) value, round(100.0*count(o.opp_id)/count(DISTINCT h.mql_id),1) opps_per_100
FROM eda.healthy h LEFT JOIN eda.healthy_opp o USING (mql_id) GROUP BY 1 ORDER BY 1;

/* Opportunity coverage: the table keeps open and recently closed opportunities, so MQLs from April to June (0 to 2 opportunities in 483 MQLs) are not comparable with July onward (41 in 189).
Value comparisons below use MQLs created on or after 2026-07-01 only. */
\echo '== recent healthy leads (MQL on or after 2026-07-01): worked vs unworked, opportunities and value'
SELECT CASE WHEN h.logged_only THEN 'worked: logged only' WHEN h.worked THEN 'worked: status moved' ELSE 'unworked' END kind, count(DISTINCT h.mql_id) mqls,
  count(o.opp_id) opps, COALESCE(sum(o.amount),0) value, round(avg(o.amount)) avg_opp, round(100.0*count(o.opp_id)/count(DISTINCT h.mql_id),1) opps_per_100_mqls,
  round(COALESCE(sum(o.amount),0)/count(DISTINCT h.mql_id)) value_per_mql
FROM eda.healthy h LEFT JOIN eda.healthy_opp o USING (mql_id) WHERE h.mql_date >= '2026-07-01' GROUP BY 1 ORDER BY 1;
\echo '== recent healthy leads: worked rate, opportunities and value by category (categories with n>=10)'
SELECT l.dim, l.val, count(*) mqls, count(*) FILTER (WHERE l.worked) worked, round(100.0*avg(l.worked::int),1) worked_pct,
  count(o.opp_id) opps, COALESCE(sum(o.amount),0) value, round(avg(o.amount)) avg_opp, round(100.0*count(o.opp_id)/count(*),1) opps_per_100_mqls,
  round(COALESCE(sum(o.amount),0)/count(*)) value_per_mql
FROM eda.healthy_long l JOIN eda.healthy h USING (mql_id) LEFT JOIN eda.healthy_opp o USING (mql_id)
WHERE h.mql_date >= '2026-07-01' AND l.dim IN ('priority','form_group','product_interest','fit_tier','segment','employee_band','region','seniority','function')
GROUP BY 1,2 HAVING count(*)>=10 ORDER BY 1, value_per_mql DESC;

\echo '== do opportunity rates differ across worked healthy leads (MQL from 2026-07-01, worked only)? chi-square on has-opportunity, 5% critical value'
WITH w AS (SELECT l.dim, l.val, count(*) n, count(o.opp_id) o FROM eda.healthy_long l JOIN eda.healthy h USING (mql_id) LEFT JOIN eda.healthy_opp o USING (mql_id)
  WHERE h.worked AND h.mql_date>='2026-07-01' AND l.dim IN ('fit_tier','form_group','priority','segment','employee_band','region','seniority','function') GROUP BY 1,2 HAVING count(*)>=10),
t AS (SELECT dim, sum(n) N, sum(o) O, count(*) k FROM w GROUP BY 1)
SELECT w.dim, t.k categories, t.N worked_mqls, t.O opps,
  round(sum(power(w.o - w.n*t.O::numeric/t.N,2)/(w.n*t.O::numeric/t.N) + power((w.n-w.o) - w.n*(t.N-t.O)::numeric/t.N,2)/(w.n*(t.N-t.O)::numeric/t.N)),1) chi2,
  (SELECT c FROM crit WHERE df>=t.k-1 ORDER BY df LIMIT 1) crit_5pct
FROM w JOIN t USING (dim) GROUP BY w.dim,t.k,t.N,t.O ORDER BY 1;

/* ---- Added: P1 and fit tier, tier profiles, weekly report, deal size, rejection ---- */
\echo '== P1 and fit tier: healthy leads, and all 1,107 MQLs (fit tier blank = not scored)'
SELECT 'healthy' scope, priority, COALESCE(fit_tier,'(not scored)') tier, count(*) n, round(100.0*count(*)/sum(count(*)) OVER (PARTITION BY priority),1) pct_of_priority FROM eda.healthy GROUP BY 2,3
UNION ALL SELECT 'all MQLs', priority, COALESCE(fit_tier,'(not scored)'), count(*), round(100.0*count(*)/sum(count(*)) OVER (PARTITION BY priority),1) FROM eda.mql_base GROUP BY 2,3 ORDER BY 1 DESC,2,3;
\echo '== P1 trigger forms by fit tier (all MQLs)'
SELECT priority, trigger_form_id, COALESCE(fit_tier,'(not scored)') tier, count(*) FROM eda.mql_base GROUP BY 1,2,3 HAVING priority='P1' ORDER BY 2,3;

\echo '== fit tier profile (healthy leads): share of each tier by category; and worked rate'
SELECT l.dim, l.val, COALESCE(h.fit_tier,'(not scored)') tier, count(*) n,
  round(100.0*count(*)/sum(count(*)) OVER (PARTITION BY l.dim, COALESCE(h.fit_tier,'(not scored)')),1) pct_of_tier
FROM eda.healthy_long l JOIN eda.healthy h USING (mql_id) WHERE l.dim IN ('priority','form_group','trigger_form','product_interest','segment','region','employee_band','seniority','function')
GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== fit tier x fit-tier-specific tests: chi-square of category mix vs tier (tiers A-D, not scored pooled with D? kept separate), healthy leads'
WITH c AS (SELECT l.dim, COALESCE(h.fit_tier,'(not scored)') tier, l.val, count(*) n FROM eda.healthy_long l JOIN eda.healthy h USING (mql_id)
  WHERE l.dim IN ('priority','form_group','trigger_form','product_interest','segment','region','employee_band','seniority','function') GROUP BY 1,2,3),
rt AS (SELECT dim, tier, sum(n) rn FROM c GROUP BY 1,2), ct AS (SELECT dim, val, sum(n) cn FROM c GROUP BY 1,2), tt AS (SELECT dim, sum(n) N FROM c GROUP BY 1),
x AS (SELECT c.dim, sum(power(c.n - rt.rn*ct.cn::numeric/tt.N,2)/(rt.rn*ct.cn::numeric/tt.N)) chi2, (SELECT count(DISTINCT tier) FROM c c2 WHERE c2.dim=c.dim) r, (SELECT count(DISTINCT val) FROM c c3 WHERE c3.dim=c.dim) k, max(tt.N) N
  FROM c JOIN rt USING (dim,tier) JOIN ct USING (dim,val) JOIN tt USING (dim) GROUP BY c.dim)
SELECT dim, r tiers, k categories, N mqls, round(chi2,1) chi2, (r-1)*(k-1) df, round(sqrt(chi2/(N*(LEAST(r,k)-1))),3) cramers_v,
  (SELECT c FROM crit WHERE df>=(x.r-1)*(x.k-1) ORDER BY df LIMIT 1) crit_5pct FROM x ORDER BY chi2 DESC;

\echo '== weekly report, healthy leads only (same columns as weekly_report): created, worked, worked_pct. Worked = status moved in window or work logged'
SELECT date_trunc('week',h.mql_date)::date week_start, count(*) mqls_created, count(*) FILTER (WHERE h.worked) mqls_worked, round(100.0*count(*) FILTER (WHERE h.worked)/count(*),1) worked_pct
FROM eda.healthy h GROUP BY 1 ORDER BY 1;
\echo '== same, counting only status moves (as the report does)'
SELECT date_trunc('week',h.mql_date)::date week_start, count(*) mqls_created, count(*) FILTER (WHERE h.status_moved) mqls_worked, round(100.0*count(*) FILTER (WHERE h.status_moved)/count(*),1) worked_pct
FROM eda.healthy h GROUP BY 1 ORDER BY 1;

\echo '== deal size by fit tier: whole window and MQLs from 2026-07-01 (opportunity amount; avg, median, min, max, total)'
SELECT 'whole window' scope, COALESCE(h.fit_tier,'(not scored)') tier, count(*) opps, sum(o.amount) total, round(avg(o.amount)) avg_amt, percentile_cont(0.5) WITHIN GROUP (ORDER BY o.amount) median_amt, min(o.amount), max(o.amount)
FROM eda.healthy_opp o JOIN eda.healthy h USING (mql_id) GROUP BY 2
UNION ALL SELECT 'MQL from 07-01', COALESCE(h.fit_tier,'(not scored)'), count(*), sum(o.amount), round(avg(o.amount)), percentile_cont(0.5) WITHIN GROUP (ORDER BY o.amount), min(o.amount), max(o.amount)
FROM eda.healthy_opp o JOIN eda.healthy h USING (mql_id) WHERE h.mql_date>='2026-07-01' GROUP BY 2 ORDER BY 1 DESC,2;
\echo '== deal size by other criteria (all 43 opportunities on healthy leads)'
SELECT l.dim, l.val, count(*) opps, sum(o.amount) total, round(avg(o.amount)) avg_amt, percentile_cont(0.5) WITHIN GROUP (ORDER BY o.amount) median_amt, min(o.amount), max(o.amount)
FROM eda.healthy_long l JOIN eda.healthy_opp o USING (mql_id) WHERE l.dim IN ('priority','form_group','trigger_form','product_interest','segment','region','employee_band','seniority','function','month')
GROUP BY 1,2 ORDER BY 1, avg_amt DESC;
\echo '== deal size by opportunity product and stage'
SELECT product, count(*) opps, sum(amount) total, round(avg(amount)) avg_amt FROM eda.healthy_opp GROUP BY 1 ORDER BY 1;

\echo '== rejection rate by fit tier (healthy leads): Disqualified (status today) over MQLs that left status MQL, and over all MQLs in tier'
SELECT COALESCE(fit_tier,'(not scored)') tier, count(*) mqls, count(*) FILTER (WHERE status_today<>'MQL') left_mql,
  count(*) FILTER (WHERE status_today='Disqualified') disqualified, count(*) FILTER (WHERE status_today IN ('Accepted','Working','Converted')) advanced,
  round(100.0*count(*) FILTER (WHERE status_today='Disqualified')/NULLIF(count(*) FILTER (WHERE status_today<>'MQL'),0),1) rejection_pct_of_left,
  round(100.0*count(*) FILTER (WHERE status_today='Disqualified')/count(*),1) rejection_pct_of_all
FROM eda.healthy GROUP BY 1 ORDER BY 1;
\echo '== rejection rate by fit tier, MQLs from 2026-07-01 only'
SELECT COALESCE(fit_tier,'(not scored)') tier, count(*) mqls, count(*) FILTER (WHERE status_today<>'MQL') left_mql,
  count(*) FILTER (WHERE status_today='Disqualified') disqualified, round(100.0*count(*) FILTER (WHERE status_today='Disqualified')/NULLIF(count(*) FILTER (WHERE status_today<>'MQL'),0),1) rejection_pct_of_left
FROM eda.healthy WHERE mql_date>='2026-07-01' GROUP BY 1 ORDER BY 1;
\echo '== rejection rate by other criteria (healthy leads, % of MQLs that left status MQL)'
SELECT l.dim, l.val, count(*) FILTER (WHERE h.status_today<>'MQL') left_mql, count(*) FILTER (WHERE h.status_today='Disqualified') disqualified,
  round(100.0*count(*) FILTER (WHERE h.status_today='Disqualified')/NULLIF(count(*) FILTER (WHERE h.status_today<>'MQL'),0),1) rejection_pct
FROM eda.healthy_long l JOIN eda.healthy h USING (mql_id) WHERE l.dim IN ('priority','form_group','segment','region','employee_band','seniority','function','product_interest')
GROUP BY 1,2 HAVING count(*) FILTER (WHERE h.status_today<>'MQL')>=10 ORDER BY 1,5 DESC;
