/* I8 — Routing.
Hypothesis: MQLs with no real owner (SYS-QUEUE, #mql-unassigned, no_region_match, no account) are not worked.
Flags: F1 owner role System; F2 routing reason no_region_match; F3 alert channel #mql-unassigned; F4 contact has no account_id.
Refuted if: worked rate equals normally routed MQLs. Reconciles to 1,107. */
\echo '== flag counts and worked rate (each flag, and normally routed = none of F1..F3)'
SELECT 'F1 owner System' flag, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM eda.mql_base WHERE owner_role='System'
UNION ALL SELECT 'F2 no_region_match', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base WHERE routing_reason='no_region_match'
UNION ALL SELECT 'F3 #mql-unassigned alert', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base WHERE alert_channel='#mql-unassigned'
UNION ALL SELECT 'F4 no account', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base WHERE account_id IS NULL
UNION ALL SELECT 'F4 no account, real owner (not queue)', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base WHERE account_id IS NULL AND owner_role<>'System'
UNION ALL SELECT 'none of F1-F4', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base WHERE owner_role<>'System' AND routing_reason<>'no_region_match' AND account_id IS NOT NULL
UNION ALL SELECT 'all', count(*), sum(worked_bus::int), round(100.0*avg(worked_bus::int),1) FROM eda.mql_base;
\echo '== overlap cross-tab: F1 owner System x F2 reason x F3 channel x F4 no account x import'
SELECT owner_role='System' f1, routing_reason='no_region_match' f2, alert_channel='#mql-unassigned' f3, account_id IS NULL f4, source='list_import' import,
  count(*) n, sum(worked_bus::int) worked
FROM eda.mql_base GROUP BY 1,2,3,4,5 ORDER BY 6 DESC;
\echo '== no-account MQLs routed to a real owner: any worked? reason'
SELECT routing_reason, owner_role, count(*) n, sum(worked_bus::int) worked FROM eda.mql_base WHERE account_id IS NULL GROUP BY 1,2 ORDER BY 1,2;
\echo '== who eventually changes the status of queue / no-account MQLs (any time through pull date)'
SELECT CASE WHEN b.owner_role='System' THEN 'queue' WHEN b.account_id IS NULL THEN 'no account, real owner' ELSE 'normal' END grp,
  coalesce(h.changed_by,'(never)') changed_by, coalesce(h.new_status,'-') new_status, count(*) n
FROM eda.mql_base b LEFT JOIN eda.first_change h USING (mql_id)
WHERE b.owner_role='System' OR b.account_id IS NULL OR b.owner_role='AD'
GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== queue MQLs: any status change in window (should be 0), any ad_activity at all'
SELECT count(*) n, count(*) FILTER (WHERE worked_bus) in_window, count(*) FILTER (WHERE first_change_at IS NOT NULL) ever_changed,
  count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_activity_in_window
FROM eda.mql_base WHERE owner_role='System';
\echo '== normally routed MQLs same weeks as queue MQLs (post 2026-07-01): worked rate'
SELECT owner_role='System' queue, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE mql_timestamp>='2026-07-01' AND source<>'list_import' GROUP BY 1 ORDER BY 1;
