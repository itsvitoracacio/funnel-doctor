/* S5 — Which segments are structurally different?
Segments (flags): import; queue owner (SYS-QUEUE); no_region_match; no account_id; inactive AD owner (active=false);
no alert; alert undelivered; customer account (customer_status='Customer'). Exploratory extra: former customer.
Output: size and worked rate (whole window, pre-drop, post-drop), pairwise overlap matrix, exact-combination table.
Reconciles to 1,107 MQLs (segment sizes overlap, so they do not sum; the combination table does).
*/
CREATE OR REPLACE VIEW eda.s5_flags AS
SELECT b.mql_id, b.period, b.worked_bus, b.worked_cal,
  b.source='list_import' AS f_import, b.owner_role='System' AS f_queue, b.routing_reason='no_region_match' AS f_noregion,
  b.account_id IS NULL AS f_noacct, (b.owner_role='AD' AND NOT b.owner_active) AS f_inactive,
  b.alert_channel IS NULL AS f_noalert, COALESCE(b.alert_delivered=false,false) AS f_undeliv,
  COALESCE(b.customer_status='Customer',false) AS f_customer, COALESCE(b.customer_status='Former Customer',false) AS f_former
FROM eda.mql_base b;

\echo '== S5a segment sizes and worked rates (x-note: inactive-AD MQLs timed before/after owner end_date shown in S5d)'
SELECT seg, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) rate,
  count(*) FILTER (WHERE period='pre-drop') n_b, round(100.0*avg(worked_bus::int) FILTER (WHERE period='pre-drop'),1) r_b,
  count(*) FILTER (WHERE period='post-drop') n_p, round(100.0*avg(worked_bus::int) FILTER (WHERE period='post-drop'),1) r_p
FROM eda.s5_flags f, LATERAL (VALUES ('list import',f_import),('SYS-QUEUE owner',f_queue),('no_region_match',f_noregion),('no account',f_noacct),
  ('inactive AD owner',f_inactive),('no alert',f_noalert),('alert undelivered',f_undeliv),('customer account',f_customer),('(exploratory) former customer',f_former),
  ('none of the 8 segments', NOT (f_import OR f_queue OR f_noregion OR f_noacct OR f_inactive OR f_noalert OR f_undeliv OR f_customer)),
  ('ALL MQLs', true)) s(seg, hit)
WHERE hit GROUP BY seg ORDER BY CASE seg WHEN 'ALL MQLs' THEN 99 WHEN 'none of the 8 segments' THEN 98 ELSE 0 END, seg;

\echo '== S5b pairwise overlap (count of MQLs in both)'
WITH l AS (SELECT mql_id, k FROM eda.s5_flags f, LATERAL (VALUES ('import',f_import),('queue',f_queue),('noregion',f_noregion),('noacct',f_noacct),
  ('inactive',f_inactive),('noalert',f_noalert),('undeliv',f_undeliv),('customer',f_customer)) v(k,h) WHERE h)
SELECT a.k, count(*) FILTER (WHERE b.k='import') import, count(*) FILTER (WHERE b.k='queue') queue, count(*) FILTER (WHERE b.k='noregion') noregion,
  count(*) FILTER (WHERE b.k='noacct') noacct, count(*) FILTER (WHERE b.k='inactive') inactive, count(*) FILTER (WHERE b.k='noalert') noalert,
  count(*) FILTER (WHERE b.k='undeliv') undeliv, count(*) FILTER (WHERE b.k='customer') customer
FROM l a JOIN l b USING (mql_id) GROUP BY a.k ORDER BY a.k;

\echo '== S5c exact flag combinations (sum n = 1,107)'
SELECT concat_ws('+', CASE WHEN f_import THEN 'import' END, CASE WHEN f_queue THEN 'queue' END, CASE WHEN f_noregion THEN 'noregion' END,
  CASE WHEN f_noacct THEN 'noacct' END, CASE WHEN f_inactive THEN 'inactive' END, CASE WHEN f_noalert THEN 'noalert' END,
  CASE WHEN f_undeliv THEN 'undeliv' END, CASE WHEN f_customer THEN 'customer' END) AS combo,
  count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) rate,
  count(*) FILTER (WHERE period='pre-drop') n_b, count(*) FILTER (WHERE period='post-drop') n_p
FROM eda.s5_flags GROUP BY 1 ORDER BY n DESC;

\echo '== S5d inactive-AD MQLs: MQL time vs owner end_date; undelivered alerts vs region'
SELECT 'inactive AD: mql on/after owner end_date' k, count(*) FILTER (WHERE mql_timestamp::date >= owner_end_date) n_after_end,
  count(*) FILTER (WHERE mql_timestamp::date < owner_end_date) n_before_end, count(*) n, min(mql_timestamp)::date first_mql, max(mql_timestamp)::date last_mql
FROM eda.mql_base WHERE owner_role='AD' AND NOT owner_active;
SELECT alert_channel, alert_delivered, count(*) n, min(mql_timestamp)::date first_d, max(mql_timestamp)::date last_d, sum(worked_bus::int) w
FROM eda.mql_base WHERE alert_channel='#mql-emea' AND mql_timestamp >= '2026-08-01' GROUP BY 1,2;
\echo '== S5e check: customer accounts worked (any status, any window) and who changed'
SELECT customer_status, count(*) n, sum(worked_bus::int) w_in_window, count(first_change_at) any_change, count(*) FILTER (WHERE status_today<>'MQL') status_moved
FROM eda.mql_base GROUP BY 1;
