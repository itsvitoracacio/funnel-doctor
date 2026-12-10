/* attribution — Tables A and B.
Each MQL gets the first bucket it matches (order = MQL path); buckets 1-9 are failure buckets (9 = work logged but status not updated, I17), 10 = no failure (the control, worked and unworked).
Flags (independent, all 1,107 MQLs):
 f1 list import (I1/I10)            f2 no real owner: owner SYS-QUEUE or contact without account (I8)
 f3 owner left before window end (I5)   f4 owner not the account AD as of date, or region mismatch (I6/I7)
 f5 alert undelivered (I9)          f6 alert later than 25% of the window (I11)
 f7 Customer account (I15)          f8 newsletter MQL created at/after 2026-06-30 14:34:34 UTC (I19)
 f9 unworked MQL with seller activity logged in the window (I17; f9_any = activity on any MQL, used only in the alternative)
Control = MQLs in no failure bucket 1-9 (bucket 10, worked and unworked), same priority and period. Bucket 9 is defined on unworked MQLs only, so its excess is partly mechanical; the alternative (activity on any MQL) is reported below.
excess = unworked in bucket - MQLs in bucket x control unworked rate, summed over priority x period cells; a bucket with excess <= 0 is reported as no effect (0).
Reconciles: 1,107 MQLs; X = 760; Table A rows sum to X. */
CREATE SCHEMA IF NOT EXISTS eda;
SET timezone = 'UTC';
DROP TABLE IF EXISTS eda.mql_attr CASCADE;
CREATE TABLE eda.mql_attr AS
SELECT b.mql_id, b.period, b.wk, b.priority, b.owner_at_mql, b.owner_role, b.form_group, b.product_interest, b.mql_timestamp,
  b.worked_bus, NOT b.worked_bus AS unworked,
  (b.source='list_import') f1,
  (b.owner_role='System' OR b.account_id IS NULL) f2,
  (b.owner_end_date IS NOT NULL AND b.owner_end_date::timestamptz <= b.window_end_bus) f3,
  (b.account_id IS NOT NULL AND b.owner_role='AD' AND (b.owner_at_mql <> b.account_ad_asof OR b.owner_region <> b.account_region)) f4,
  (b.alert_delivered IS FALSE) f5,
  COALESCE(b.alert_sent_at - b.mql_timestamp > 0.25*(b.window_end_bus - b.mql_timestamp), false) f6,
  COALESCE(b.customer_status='Customer', false) f7,
  (b.form_group='newsletter' AND b.mql_timestamp >= '2026-06-30 14:34:34+00') f8,
  (b.ad_acts_in_window + b.ae_acts_in_window > 0 AND NOT b.worked_bus) f9,
  (b.ad_acts_in_window + b.ae_acts_in_window > 0) f9_any
FROM eda.mql_base b;
ALTER TABLE eda.mql_attr ADD COLUMN bucket int;
UPDATE eda.mql_attr SET bucket = CASE WHEN f1 THEN 1 WHEN f2 THEN 2 WHEN f3 THEN 3 WHEN f4 THEN 4 WHEN f5 THEN 5 WHEN f6 THEN 6
  WHEN f7 THEN 7 WHEN f8 THEN 8 WHEN f9 THEN 9 ELSE 10 END;
ALTER TABLE eda.mql_attr ADD PRIMARY KEY (mql_id);
CREATE OR REPLACE VIEW eda.bucket_names AS
SELECT * FROM (VALUES (1,'1 List import (I1, I10)'),(2,'2 No real owner (I8)'),(3,'3 Owner left (I5)'),(4,'4 Wrong AD or region (I6, I7)'),
 (5,'5 Alert not delivered (I9)'),(6,'6 Alert late (I11)'),(7,'7 Customer account (I15)'),(8,'8 Newsletter after 2026-06-30 (I19)'),
 (9,'9 Work logged, status not updated (I17)'),(10,'10 No failure (control)')) t(bucket, name);
CREATE OR REPLACE VIEW eda.attr_control AS
SELECT period, priority, count(*) n, sum(unworked::int) u, avg(unworked::int) rate FROM eda.mql_attr WHERE bucket = 10 GROUP BY 1,2;
CREATE OR REPLACE VIEW eda.attr_cells AS
SELECT a.bucket, a.period, a.priority, count(*) n, sum(a.unworked::int) u, c.rate ctrl, count(*)*c.rate exp_u, sum(a.unworked::int) - count(*)*c.rate ex
FROM eda.mql_attr a JOIN eda.attr_control c USING (period, priority) GROUP BY a.bucket, a.period, a.priority, c.rate;

\echo '== reconcile: MQLs, unworked, worked in buckets 1-8 (expect 0), bucket counts'
SELECT count(*) mqls, sum(unworked::int) x, count(*) FILTER (WHERE worked_bus AND bucket<=9) worked_in_failure_buckets FROM eda.mql_attr;
\echo '== independent flag counts: all MQLs / unworked / worked, and flag-set overlap size'
SELECT 'f1 list import' flag, count(*) FILTER (WHERE f1) n, count(*) FILTER (WHERE f1 AND unworked) unworked, count(*) FILTER (WHERE f1 AND worked_bus) worked FROM eda.mql_attr
UNION ALL SELECT 'f2 no real owner', count(*) FILTER (WHERE f2), count(*) FILTER (WHERE f2 AND unworked), count(*) FILTER (WHERE f2 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f3 owner left', count(*) FILTER (WHERE f3), count(*) FILTER (WHERE f3 AND unworked), count(*) FILTER (WHERE f3 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f4 wrong AD or region', count(*) FILTER (WHERE f4), count(*) FILTER (WHERE f4 AND unworked), count(*) FILTER (WHERE f4 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f5 alert undelivered', count(*) FILTER (WHERE f5), count(*) FILTER (WHERE f5 AND unworked), count(*) FILTER (WHERE f5 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f6 alert late', count(*) FILTER (WHERE f6), count(*) FILTER (WHERE f6 AND unworked), count(*) FILTER (WHERE f6 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f7 customer', count(*) FILTER (WHERE f7), count(*) FILTER (WHERE f7 AND unworked), count(*) FILTER (WHERE f7 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f8 newsletter after cutoff', count(*) FILTER (WHERE f8), count(*) FILTER (WHERE f8 AND unworked), count(*) FILTER (WHERE f8 AND worked_bus) FROM eda.mql_attr
UNION ALL SELECT 'f9 activity in window', count(*) FILTER (WHERE f9), count(*) FILTER (WHERE f9 AND unworked), count(*) FILTER (WHERE f9 AND worked_bus) FROM eda.mql_attr;
\echo '== overlap matrix (MQLs flagged by both), flags 1-8'
WITH f AS (SELECT mql_id, unnest(ARRAY[CASE WHEN f1 THEN 1 END, CASE WHEN f2 THEN 2 END, CASE WHEN f3 THEN 3 END, CASE WHEN f4 THEN 4 END, CASE WHEN f5 THEN 5 END,
  CASE WHEN f6 THEN 6 END, CASE WHEN f7 THEN 7 END, CASE WHEN f8 THEN 8 END, CASE WHEN f9 THEN 9 END]) fl FROM eda.mql_attr)
SELECT a.fl flag_a, count(*) FILTER (WHERE b.fl=1) f1, count(*) FILTER (WHERE b.fl=2) f2, count(*) FILTER (WHERE b.fl=3) f3, count(*) FILTER (WHERE b.fl=4) f4,
  count(*) FILTER (WHERE b.fl=5) f5, count(*) FILTER (WHERE b.fl=6) f6, count(*) FILTER (WHERE b.fl=7) f7, count(*) FILTER (WHERE b.fl=8) f8, count(*) FILTER (WHERE b.fl=9) f9
FROM f a JOIN f b ON a.mql_id=b.mql_id WHERE a.fl IS NOT NULL AND b.fl IS NOT NULL GROUP BY 1 ORDER BY 1;
\echo '== MQLs in 0 / 1 / 2+ of flags 1-8 (reconcile 1,107)'
SELECT (f1::int+f2::int+f3::int+f4::int+f5::int+f6::int+f7::int+f8::int) n_flags, count(*) mqls, sum(unworked::int) unworked FROM eda.mql_attr GROUP BY 1 ORDER BY 1;
\echo '== control cells (priority x period): n, unworked, rate'
SELECT period, priority, n, u, round(100*rate,1) unworked_pct, n<20 low_n FROM eda.attr_control ORDER BY 1 DESC, 2;

\echo '== TABLE A (scope: whole window / pre-drop / post-drop)'
WITH s AS (SELECT 'whole window' scope, bucket, sum(n) n, sum(u) u, sum(exp_u) exp_u, sum(ex) ex FROM eda.attr_cells GROUP BY bucket
  UNION ALL SELECT period, bucket, sum(n), sum(u), sum(exp_u), sum(ex) FROM eda.attr_cells GROUP BY period, bucket),
r AS (SELECT s.scope, s.bucket, bn.name, s.n::int mqls, s.u::int unworked, round(100*s.exp_u/NULLIF(s.n,0),1) ctrl_unworked_pct,
  CASE WHEN s.bucket>=10 THEN NULL ELSE round(GREATEST(s.ex,0)::numeric,1) END excess_attrib, round(s.ex::numeric,1) raw_excess
  FROM s JOIN eda.bucket_names bn USING (bucket))
SELECT * FROM r ORDER BY CASE scope WHEN 'whole window' THEN 1 WHEN 'pre-drop' THEN 2 ELSE 3 END, bucket;
\echo '== TABLE A totals: X, sum of excess (failure buckets 1-9, each floored at 0), not worked with no failure'
WITH s AS (SELECT 'whole window' scope, bucket, sum(u) u, sum(ex) ex FROM eda.attr_cells GROUP BY bucket
  UNION ALL SELECT period, bucket, sum(u), sum(ex) FROM eda.attr_cells GROUP BY period, bucket)
SELECT scope, sum(u)::int x, round(sum(GREATEST(ex,0)) FILTER (WHERE bucket<=9)::numeric,1) sum_excess,
  round((sum(u) - sum(GREATEST(ex,0)) FILTER (WHERE bucket<=9))::numeric,1) no_failure_row,
  round(100*sum(GREATEST(ex,0)) FILTER (WHERE bucket<=9)/sum(u),1) pct_x_attributed
FROM s GROUP BY scope ORDER BY CASE scope WHEN 'whole window' THEN 1 WHEN 'pre-drop' THEN 2 ELSE 3 END;

\echo '== TABLE A sub-split: bucket 1 (imports by where they went) and bucket 2 (queue vs no-account routed by country), unworked in bucket, with excess at the bucket control rate'
WITH j AS (SELECT a.*, c.rate FROM eda.mql_attr a JOIN eda.attr_control c USING (period, priority))
SELECT bucket, CASE WHEN bucket=1 THEN CASE WHEN owner_role='System' THEN 'import, queue owner' WHEN f2 THEN 'import, no account, real owner' ELSE 'import, account holder' END
  WHEN bucket=2 THEN CASE WHEN owner_role='System' AND NOT EXISTS (SELECT 1 FROM eda.mql_base m WHERE m.mql_id=j.mql_id AND m.account_id IS NULL) THEN 'queue, account without AD'
                          WHEN owner_role='System' THEN 'queue, no account' ELSE 'no account, routed by country to a real AD' END END sub,
  count(*) mqls, sum(unworked::int) unworked, round((sum(unworked::int) - sum(rate))::numeric,1) excess
FROM j WHERE bucket IN (1,2) GROUP BY 1,2 ORDER BY 1,2;

\echo '== TABLE A alternatives: activity flagged on ANY MQL (f9_any). A: control = no flag in 1-8 (activity MQLs stay in the control); B: control = no flag in 1-8 and no activity'
WITH m AS (SELECT a.*, CASE WHEN f1 THEN 1 WHEN f2 THEN 2 WHEN f3 THEN 3 WHEN f4 THEN 4 WHEN f5 THEN 5 WHEN f6 THEN 6 WHEN f7 THEN 7 WHEN f8 THEN 8 WHEN f9_any THEN 9 ELSE 10 END ab FROM eda.mql_attr a),
ca AS (SELECT period, priority, avg(unworked::int) rate FROM m WHERE ab>=9 GROUP BY 1,2),
cb AS (SELECT period, priority, avg(unworked::int) rate FROM m WHERE ab=10 GROUP BY 1,2)
SELECT 'A control incl. activity MQLs' alt, round((sum(unworked::int) FILTER (WHERE ab<=8) - sum(ca.rate) FILTER (WHERE ab<=8))::numeric,1) excess_1_8,
  round((sum(unworked::int) FILTER (WHERE ab=9) - sum(ca.rate) FILTER (WHERE ab=9))::numeric,1) raw_excess_9 FROM m JOIN ca USING (period, priority)
UNION ALL SELECT 'B control without activity MQLs', round((sum(unworked::int) FILTER (WHERE ab<=8) - sum(cb.rate) FILTER (WHERE ab<=8))::numeric,1),
  round((sum(unworked::int) FILTER (WHERE ab=9) - sum(cb.rate) FILTER (WHERE ab=9))::numeric,1) FROM m JOIN cb USING (period, priority);
SELECT period, round(100*avg(unworked::int),1) control_unworked_pct FROM eda.mql_attr WHERE bucket=10 GROUP BY 1 ORDER BY 1 DESC;

\echo '== TABLE B: prevalence, worked rate and counterfactual lift by bucket (failure buckets 1-9; bucket 10 is the control)'
WITH n AS (SELECT period, count(*) N, sum(worked_bus::int) W FROM eda.mql_attr GROUP BY 1),
b AS (SELECT bucket, period, sum(n) n, sum(u) u, sum(n*(1-ctrl)) cf_worked FROM eda.attr_cells GROUP BY 1,2)
SELECT bn.name, round(100.0*pre.n/(SELECT N FROM n WHERE period='pre-drop'),1) prev_pre, round(100.0*post.n/(SELECT N FROM n WHERE period='post-drop'),1) prev_post,
  round(100.0*(pre.n-pre.u)/NULLIF(pre.n,0),1) worked_pre, round(100.0*(post.n-post.u)/NULLIF(post.n,0),1) worked_post,
  round((100.0*(post.cf_worked-(post.n-post.u))/(SELECT N FROM n WHERE period='post-drop'))::numeric,2) lift_post_pts,
  round((100.0*(pre.cf_worked-(pre.n-pre.u))/(SELECT N FROM n WHERE period='pre-drop'))::numeric,2) lift_pre_pts,
  round((100.0*(post.cf_worked-(post.n-post.u))/(SELECT N FROM n WHERE period='post-drop') - 100.0*(pre.cf_worked-(pre.n-pre.u))/(SELECT N FROM n WHERE period='pre-drop'))::numeric,2) net_explained_pts
FROM eda.bucket_names bn LEFT JOIN b pre ON pre.bucket=bn.bucket AND pre.period='pre-drop' LEFT JOIN b post ON post.bucket=bn.bucket AND post.period='post-drop'
WHERE bn.bucket<=9 ORDER BY bn.bucket;
\echo '== TABLE B totals: actual rates, drop, sum of lifts, unexplained drop'
WITH n AS (SELECT period, count(*) N, sum(worked_bus::int) W FROM eda.mql_attr GROUP BY 1),
l AS (SELECT period, sum(n*(1-ctrl)) cf FROM eda.attr_cells WHERE bucket<=9 GROUP BY 1)
SELECT round(100.0*(SELECT W FROM n WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop'),2) pre_rate,
  round(100.0*(SELECT W FROM n WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop'),2) post_rate,
  round(100.0*(SELECT W FROM n WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop') - 100.0*(SELECT W FROM n WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop'),2) drop_pts,
  round(100.0*(SELECT cf FROM l WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop'),2) lift_pre_total,
  round(100.0*(SELECT cf FROM l WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop'),2) lift_post_total,
  round(100.0*(SELECT cf FROM l WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop') - 100.0*(SELECT cf FROM l WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop'),2) net_explained_total,
  round((100.0*(SELECT W FROM n WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop') - 100.0*(SELECT W FROM n WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop'))
   - (100.0*(SELECT cf FROM l WHERE period='post-drop')/(SELECT N FROM n WHERE period='post-drop') - 100.0*(SELECT cf FROM l WHERE period='pre-drop')/(SELECT N FROM n WHERE period='pre-drop')),2) unexplained_pts;
\echo '== control (bucket 10) worked rate pre vs post by priority (this part of the drop is unexplained)'
SELECT period, priority, n, u, round(100*(1-rate),1) worked_pct FROM eda.attr_control ORDER BY 1 DESC, 2;
SELECT period, count(*) n, round(100.0*avg(worked_bus::int),1) worked_pct FROM eda.mql_attr WHERE bucket=10 GROUP BY 1 ORDER BY 1 DESC;
\echo '== split of the actual drop by period composition: share of MQLs in buckets 1-9 pre vs post'
SELECT period, count(*) mqls, count(*) FILTER (WHERE bucket<=9) in_failure, round(100.0*count(*) FILTER (WHERE bucket<=9)/count(*),1) pct_in_failure FROM eda.mql_attr GROUP BY 1 ORDER BY 1 DESC;

\echo '== RESIDUAL drivers (control set = bucket 10): unworked rate by form group, product, priority, AD load (MQLs the owner received in the prior 7 days)'
CREATE OR REPLACE VIEW eda.attr_control_set AS
SELECT a.*, (SELECT count(*) FROM eda.mql_attr p WHERE p.owner_at_mql=a.owner_at_mql AND p.mql_timestamp < a.mql_timestamp AND p.mql_timestamp >= a.mql_timestamp - interval '7 days') load_7d
FROM eda.mql_attr a WHERE a.bucket = 10;
SELECT 'form group' driver, form_group val, period, count(*) n, sum(unworked::int) u, round(100.0*avg(unworked::int),1) unworked_pct, count(*)<20 low_n FROM eda.attr_control_set GROUP BY 2,3
UNION ALL SELECT 'product', coalesce(product_interest,'n/a (webinar)'), period, count(*), sum(unworked::int), round(100.0*avg(unworked::int),1), count(*)<20 FROM eda.attr_control_set GROUP BY 2,3
UNION ALL SELECT 'priority', priority, period, count(*), sum(unworked::int), round(100.0*avg(unworked::int),1), count(*)<20 FROM eda.attr_control_set GROUP BY 2,3
UNION ALL SELECT 'AD load 7d', CASE WHEN load_7d<=2 THEN '0-2' WHEN load_7d<=5 THEN '3-5' ELSE '6+' END, period, count(*), sum(unworked::int), round(100.0*avg(unworked::int),1), count(*)<20 FROM eda.attr_control_set GROUP BY 2,3
ORDER BY 1,2,3 DESC;
\echo '== residual drivers, whole window (control set)'
SELECT 'form group' driver, form_group val, count(*) n, round(100.0*avg(unworked::int),1) unworked_pct FROM eda.attr_control_set GROUP BY 2
UNION ALL SELECT 'product', coalesce(product_interest,'n/a (webinar)'), count(*), round(100.0*avg(unworked::int),1) FROM eda.attr_control_set GROUP BY 2
UNION ALL SELECT 'priority', priority, count(*), round(100.0*avg(unworked::int),1) FROM eda.attr_control_set GROUP BY 2
UNION ALL SELECT 'AD load 7d', CASE WHEN load_7d<=2 THEN '0-2' WHEN load_7d<=5 THEN '3-5' ELSE '6+' END, count(*), round(100.0*avg(unworked::int),1) FROM eda.attr_control_set GROUP BY 2
ORDER BY 1,2;
\echo '== residual of the unworked: how many unworked MQLs are in the control set vs in failure buckets, and their split by form group'
SELECT count(*) FILTER (WHERE bucket=10 AND unworked) unworked_in_control, count(*) FILTER (WHERE bucket<=9 AND unworked) unworked_in_failure FROM eda.mql_attr;
SELECT form_group, count(*) FILTER (WHERE unworked) unworked_in_control FROM eda.attr_control_set GROUP BY 1 ORDER BY 2 DESC;

\echo '== TABLE A final (rounded; one block per scope): bucket, MQLs, unworked, control unworked %, excess, % of X'
WITH s AS (SELECT 'whole window' scope, bucket, sum(n) n, sum(u) u, sum(exp_u) e, sum(ex) ex FROM eda.attr_cells GROUP BY bucket
  UNION ALL SELECT period, bucket, sum(n), sum(u), sum(exp_u), sum(ex) FROM eda.attr_cells GROUP BY period, bucket),
x AS (SELECT scope, sum(u) X FROM s GROUP BY scope),
rows AS (
  SELECT sc.scope, bn.bucket, bn.name, coalesce(s.n,0)::int mqls, coalesce(s.u,0)::int unworked, round(100*s.e/NULLIF(s.n,0),1) ctrl_pct,
    CASE WHEN bn.bucket<=9 THEN round(GREATEST(coalesce(s.ex,0),0)::numeric,1) END excess
  FROM (SELECT DISTINCT scope FROM s) sc CROSS JOIN eda.bucket_names bn LEFT JOIN s ON s.scope=sc.scope AND s.bucket=bn.bucket)
SELECT r.scope, r.name, r.mqls, r.unworked, r.ctrl_pct, r.excess, round(100*r.excess/x.X,1) pct_of_x
FROM rows r JOIN x USING (scope) WHERE r.bucket<=9
UNION ALL
SELECT s.scope, 'Not worked with no failure (X minus excess)', NULL, NULL, NULL, round((sum(s.u)-sum(GREATEST(s.ex,0)) FILTER (WHERE s.bucket<=9))::numeric,1), round(100*(sum(s.u)-sum(GREATEST(s.ex,0)) FILTER (WHERE s.bucket<=9))/sum(s.u),1) FROM s GROUP BY s.scope
UNION ALL SELECT s.scope, 'X (total unworked)', NULL, sum(s.u)::int, NULL, sum(s.u)::int, 100 FROM s GROUP BY s.scope
ORDER BY 1, 2;
\echo '== sensitivity: excess if post-drop P1 control (n=5, low-n) is replaced by the pre-drop P1 control rate (post-drop P1 control has 5 MQLs)'
WITH c AS (SELECT priority, avg(unworked::int) rate FROM eda.mql_attr WHERE bucket=10 AND period='pre-drop' GROUP BY 1)
SELECT round((sum(a.unworked::int) - sum(CASE WHEN a.period='post-drop' AND a.priority='P1' THEN c.rate ELSE (SELECT rate FROM eda.attr_control k WHERE k.period=a.period AND k.priority=a.priority) END))::numeric,1) excess_failure_buckets_whole
FROM eda.mql_attr a JOIN c ON c.priority=a.priority WHERE a.bucket<=9;
SELECT round((sum(u)-sum(exp_u))::numeric,1) excess_baseline FROM eda.attr_cells WHERE bucket<=9;
