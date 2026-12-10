/* S6 — Does it matter? Pipeline from worked vs unworked MQLs.
Precondition: opportunities.contact_id joins to MQL contacts with opp.created_date >= MQL date (date granularity: opp has no time);
both groups (worked / unworked MQLs) need >= 10 opportunities, else Not applicable.
Reconciles: 1,107 MQLs (347 worked, 760 unworked); opportunities table has 68 rows.
Pairing is MQL-level: an opp counts for every MQL of its contact created on or before the opp date.
*/
\echo '== S6a opportunities table coverage'
SELECT count(*) opps, count(contact_id) with_contact, count(*) FILTER (WHERE contact_id IN (SELECT contact_id FROM mql_events)) contact_has_mql,
  min(created_date) min_created, max(created_date) max_created FROM opportunities;

\echo '== S6b precondition: opps linked to MQLs on/after MQL date, by group'
WITH l AS (SELECT b.mql_id, b.worked_bus, b.priority, b.period, o.opp_id, o.stage, o.type, o.amount, o.created_date, o.close_date
  FROM eda.mql_base b JOIN opportunities o ON o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date)
SELECT CASE WHEN worked_bus THEN 'worked' ELSE 'unworked' END grp, count(*) pairs, count(DISTINCT opp_id) opps, count(DISTINCT mql_id) mqls_with_opp
FROM l GROUP BY 1 ORDER BY 1;

\echo '== S6c opps created before the MQL (excluded by the precondition), and opps of MQL contacts overall'
SELECT count(*) FILTER (WHERE o.created_date < b.mql_timestamp::date) opp_before_mql, count(*) FILTER (WHERE o.created_date >= b.mql_timestamp::date) opp_on_after,
  count(*) FILTER (WHERE o.created_date = b.mql_timestamp::date) same_day
FROM opportunities o JOIN eda.mql_base b ON b.contact_id=o.contact_id;

\echo '== S6d the linked pairs, in full (small)'
SELECT b.mql_id, b.priority, b.period, b.worked_bus, b.first_change_status, b.first_change_by, b.mql_timestamp::date mql_d, o.opp_id, o.type, o.stage, o.created_date, o.amount
FROM eda.mql_base b JOIN opportunities o ON o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date ORDER BY o.created_date;

\echo '== S6e opportunity rate per group by priority (MQL-level: MQL has >=1 linked opp; and distinct opps / MQLs)'
SELECT b.priority, CASE WHEN b.worked_bus THEN 'worked' ELSE 'unworked' END grp, count(*) mqls,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date)) mqls_with_opp,
  round(100.0*count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date))/count(*),1) opp_rate,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date AND o.type='New Business')) mqls_with_nb_opp,
  round(100.0*count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date AND o.type='New Business'))/count(*),1) nb_opp_rate
FROM eda.mql_base b GROUP BY ROLLUP (b.priority), 2 ORDER BY 1,2;

\echo '== S6f same, excluding queue/no-account/customer/import MQLs (the 0%-worked segments) so groups are comparable'
SELECT CASE WHEN b.worked_bus THEN 'worked' ELSE 'unworked' END grp, count(*) mqls,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date)) mqls_with_opp,
  round(100.0*count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date))/count(*),1) opp_rate
FROM eda.mql_base b JOIN eda.s5_flags f USING (mql_id)
WHERE NOT (f.f_import OR f.f_queue OR f.f_noregion OR f.f_noacct OR f.f_inactive OR f.f_noalert OR f.f_undeliv OR f.f_customer) GROUP BY 1 ORDER BY 1;

\echo '== S6g lag from MQL date to opp creation (days), worked vs unworked, plus opps created BEFORE first status change on worked MQLs'
SELECT CASE WHEN b.worked_bus THEN 'worked' ELSE 'unworked' END grp, count(*) n,
  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY o.created_date - b.mql_timestamp::date))::numeric,1) med_lag_d,
  count(*) FILTER (WHERE b.first_change_at IS NOT NULL AND o.created_date < b.first_change_at::date) opp_before_status_change
FROM eda.mql_base b JOIN opportunities o ON o.contact_id=b.contact_id AND o.created_date >= b.mql_timestamp::date GROUP BY 1 ORDER BY 1;
