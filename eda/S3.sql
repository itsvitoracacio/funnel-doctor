/* S3 — Do fluctuations line up with the marketing-ops changelog and territory changes?
Output: (a) weekly series + XmR signals (limits computed from the 18 stable weeks 2026-03-30 to 2026-07-27);
(b) per event date (9 changelog dates; the territory change is also 2026-09-01): rate and worked count for the
4 MQL weeks before vs 4 weeks after the event week (event week excluded; Monday-start), overall and by owner region;
(c) daily worked rate for MQLs created 2026-08-03 to 2026-08-31, and the best single split date.
Reconciles: weekly created sums to 1,107 over 27 weeks. Event windows truncated by data (starts 2026-04-01, ends 2026-09-30) are flagged by weeks_with_data.
Ruling an event out is possible; proving one is not.
*/
CREATE OR REPLACE VIEW eda.s3_weekly AS
SELECT wk, period, count(*) created, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) rate
FROM eda.mql_base GROUP BY 1,2;

\echo '== S3a weekly series with XmR (baseline mean, limits = mean +- 2.66 * mean moving range, from the 18 stable weeks)'
WITH base AS (SELECT wk, rate, abs(rate - lag(rate) OVER (ORDER BY wk)) mr FROM eda.s3_weekly WHERE wk BETWEEN '2026-03-30' AND '2026-07-27'),
lim AS (SELECT avg(rate) mean, avg(mr) mr_bar, avg(rate)+2.66*avg(mr) ucl, avg(rate)-2.66*avg(mr) lcl, 3.268*avg(mr) mr_ucl FROM base),
s AS (SELECT w.*, l.*, abs(w.rate - lag(w.rate) OVER (ORDER BY w.wk)) mr_w,
        (w.rate < l.mean)::int below FROM eda.s3_weekly w, lim l)
SELECT wk, period, created, worked, rate, round(mean,1) mean, round(lcl,1) lcl, round(ucl,1) ucl,
  CASE WHEN rate > ucl THEN 'ABOVE UCL' WHEN rate < lcl THEN 'BELOW LCL' END out_of_limits,
  round(mr_w,1) mr, CASE WHEN mr_w > mr_ucl THEN 'MR SIGNAL' END mr_signal,
  CASE WHEN rate < mean AND lag(rate,1) OVER (ORDER BY wk) < mean AND lag(rate,2) OVER (ORDER BY wk) < mean AND lag(rate,3) OVER (ORDER BY wk) < mean
        AND lag(rate,4) OVER (ORDER BY wk) < mean AND lag(rate,5) OVER (ORDER BY wk) < mean AND lag(rate,6) OVER (ORDER BY wk) < mean
        AND lag(rate,7) OVER (ORDER BY wk) < mean THEN 'RUN OF 8 BELOW' END run8
FROM s ORDER BY wk;

\echo '== S3a-limits'
WITH base AS (SELECT wk, rate, abs(rate - lag(rate) OVER (ORDER BY wk)) mr FROM eda.s3_weekly WHERE wk BETWEEN '2026-03-30' AND '2026-07-27')
SELECT count(*) weeks, round(avg(rate),1) mean, round(avg(mr),1) mr_bar, round(avg(rate)-2.66*avg(mr),1) lcl, round(avg(rate)+2.66*avg(mr),1) ucl, round(3.268*avg(mr),1) mr_ucl FROM base;

\echo '== S3a-recon'
SELECT count(*) weeks, sum(created) created FROM eda.s3_weekly;

\echo '== S3b events: 4 MQL weeks before vs 4 after the event week, overall'
CREATE OR REPLACE VIEW eda.s3_events AS
SELECT d::date AS ev_date, date_trunc('week', d::date)::date AS ev_wk, ev FROM (VALUES
 ('2026-04-14','ESP change (newsletter)'),('2026-05-19','Summit badge-scan import'),('2026-06-09','Meta crypto glossary campaign'),
 ('2026-07-06','Routing tool auto-convert rule'),('2026-08-03','Paid social realloc (Beacon)'),('2026-08-04','CMS migration, forms rebuilt'),
 ('2026-08-14','Beacon launch'),('2026-08-18','Slack inactive channels archived'),('2026-09-01','FY27 territory changes / ADs left')) v(d, ev);

WITH x AS (
 SELECT e.ev_date, e.ev, b.owner_region, b.worked_bus, b.wk,
  CASE WHEN b.wk >= e.ev_wk - 28 AND b.wk < e.ev_wk THEN 'before' WHEN b.wk > e.ev_wk AND b.wk <= e.ev_wk + 28 THEN 'after' END side
 FROM eda.s3_events e JOIN eda.mql_base b ON b.wk BETWEEN e.ev_wk - 28 AND e.ev_wk + 28)
SELECT ev_date, ev,
  count(*) FILTER (WHERE side='before') n_bef, sum(worked_bus::int) FILTER (WHERE side='before') w_bef,
  round(100.0*avg(worked_bus::int) FILTER (WHERE side='before'),1) r_bef, count(DISTINCT wk) FILTER (WHERE side='before') wks_bef,
  count(*) FILTER (WHERE side='after') n_aft, sum(worked_bus::int) FILTER (WHERE side='after') w_aft,
  round(100.0*avg(worked_bus::int) FILTER (WHERE side='after'),1) r_aft, count(DISTINCT wk) FILTER (WHERE side='after') wks_aft,
  round(100.0*(avg(worked_bus::int) FILTER (WHERE side='after') - avg(worked_bus::int) FILTER (WHERE side='before')),1) chg_pts,
  round((sum(worked_bus::int) FILTER (WHERE side='after'))::numeric/NULLIF(count(DISTINCT wk) FILTER (WHERE side='after'),0) - (sum(worked_bus::int) FILTER (WHERE side='before'))::numeric/NULLIF(count(DISTINCT wk) FILTER (WHERE side='before'),0),1) chg_worked_per_wk
FROM x WHERE side IS NOT NULL GROUP BY ev_date, ev ORDER BY ev_date;

\echo '== S3b events by owner region'
WITH x AS (
 SELECT e.ev_date, e.ev, coalesce(b.owner_region,'(queue)') reg, b.worked_bus,
  CASE WHEN b.wk >= e.ev_wk - 28 AND b.wk < e.ev_wk THEN 'before' WHEN b.wk > e.ev_wk AND b.wk <= e.ev_wk + 28 THEN 'after' END side
 FROM eda.s3_events e JOIN eda.mql_base b ON b.wk BETWEEN e.ev_wk - 28 AND e.ev_wk + 28)
SELECT ev_date, ev, reg,
  count(*) FILTER (WHERE side='before') n_bef, round(100.0*avg(worked_bus::int) FILTER (WHERE side='before'),1) r_bef,
  count(*) FILTER (WHERE side='after') n_aft, round(100.0*avg(worked_bus::int) FILTER (WHERE side='after'),1) r_aft,
  round(100.0*(avg(worked_bus::int) FILTER (WHERE side='after') - avg(worked_bus::int) FILTER (WHERE side='before')),1) chg_pts
FROM x WHERE side IS NOT NULL GROUP BY 1,2,3 ORDER BY 1,3;

\echo '== S3c daily worked rate, MQLs created 2026-08-03..2026-08-31 (all / EMEA / non-EMEA-AD)'
SELECT mql_timestamp::date d, to_char(mql_timestamp,'Dy') dow, count(*) n, sum(worked_bus::int) w,
  round(100.0*avg(worked_bus::int),0) rate,
  count(*) FILTER (WHERE owner_region='EMEA') n_emea, sum(worked_bus::int) FILTER (WHERE owner_region='EMEA') w_emea,
  count(*) FILTER (WHERE owner_region IN ('NA','APAC','LATAM')) n_oth, sum(worked_bus::int) FILTER (WHERE owner_region IN ('NA','APAC','LATAM')) w_oth
FROM eda.mql_base WHERE mql_timestamp >= '2026-08-03' AND mql_timestamp < '2026-09-01' GROUP BY 1,2 ORDER BY 1;

\echo '== S3c best single split date (max binomial log-likelihood gain) within 2026-08-03..2026-08-31, by segment'
WITH seg(name, flt) AS (VALUES ('all','true'),('EMEA',''),('non-EMEA AD','')),
d AS (SELECT b.*, mql_timestamp::date dd FROM eda.mql_base b WHERE mql_timestamp >= '2026-07-20' AND mql_timestamp < '2026-09-01'),
segd AS (SELECT 'all' seg, dd, worked_bus FROM d UNION ALL SELECT 'EMEA', dd, worked_bus FROM d WHERE owner_region='EMEA'
         UNION ALL SELECT 'NA/APAC/LATAM', dd, worked_bus FROM d WHERE owner_region IN ('NA','APAC','LATAM')
         UNION ALL SELECT 'all excl queue/no-account', dd, worked_bus FROM d WHERE owner_region IS NOT NULL AND account_id IS NOT NULL),
cand AS (SELECT DISTINCT seg, dd c FROM segd WHERE dd BETWEEN '2026-08-04' AND '2026-08-31'),
st AS (SELECT c.seg, c.c,
   count(*) FILTER (WHERE s.dd < c.c) n1, sum(worked_bus::int) FILTER (WHERE s.dd < c.c) w1,
   count(*) FILTER (WHERE s.dd >= c.c) n2, sum(worked_bus::int) FILTER (WHERE s.dd >= c.c) w2, count(*) n, sum(worked_bus::int) w
  FROM cand c JOIN segd s ON s.seg=c.seg GROUP BY c.seg, c.c),
ll AS (SELECT seg, c, n1, w1, n2, w2,
   (CASE WHEN w1>0 THEN w1*ln(w1::float/n1) ELSE 0 END + CASE WHEN n1>w1 THEN (n1-w1)*ln((n1-w1)::float/n1) ELSE 0 END
  + CASE WHEN w2>0 THEN w2*ln(w2::float/n2) ELSE 0 END + CASE WHEN n2>w2 THEN (n2-w2)*ln((n2-w2)::float/n2) ELSE 0 END
  - CASE WHEN w>0 THEN w*ln(w::float/n) ELSE 0 END - CASE WHEN n>w THEN (n-w)*ln((n-w)::float/n) ELSE 0 END) gain
  FROM st WHERE n1>=10 AND n2>=10),
r AS (SELECT *, row_number() OVER (PARTITION BY seg ORDER BY gain DESC) rk FROM ll)
SELECT seg, c AS best_split_date, n1 n_before, w1 w_before, round(100.0*w1/n1,1) r_before, n2 n_after, w2 w_after, round(100.0*w2/n2,1) r_after, round(gain::numeric,2) loglik_gain
FROM r WHERE rk<=3 ORDER BY seg, rk;
