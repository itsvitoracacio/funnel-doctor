/* S7 (exploratory scoping, not a plan hypothesis) — size known groups over time; profile MQLs in no known group.
Known groups, mutually exclusive, first match in this order (path order): 1 list import; 2 no real owner (SYS-QUEUE, non-import);
3 owner left (inactive AD); 4 alert undelivered; 5 customer account; 6 no account (non-queue, non-import) ; 0 none ("open").
Reconciles to 1,107 MQLs and 760 unworked.
*/
CREATE OR REPLACE VIEW eda.scope_groups AS
SELECT b.*, c.seniority, c.function AS contact_function, c.lifecycle_stage, extract(isodow FROM b.mql_timestamp)::int AS dow,
  CASE WHEN b.source='list_import' THEN '1 list import'
       WHEN b.owner_role='System' THEN '2 no real owner (queue)'
       WHEN b.owner_role='AD' AND NOT b.owner_active THEN '3 owner left'
       WHEN b.alert_delivered=false THEN '4 alert undelivered'
       WHEN b.customer_status='Customer' THEN '5 customer account'
       WHEN b.account_id IS NULL THEN '6 no account'
       ELSE '0 open (no known group)' END AS grp
FROM eda.mql_base b JOIN contacts c USING (contact_id);

\echo '== A group sizes by period (n, unworked, share of all unworked in period)'
SELECT grp, count(*) FILTER (WHERE period='pre-drop') n_b, count(*) FILTER (WHERE period='pre-drop' AND NOT worked_bus) u_b,
  count(*) FILTER (WHERE period='post-drop') n_p, count(*) FILTER (WHERE period='post-drop' AND NOT worked_bus) u_p,
  count(*) n, count(*) FILTER (WHERE NOT worked_bus) u, round(100.0*count(*) FILTER (WHERE NOT worked_bus)/760,1) pct_of_X
FROM eda.scope_groups GROUP BY ROLLUP(grp) ORDER BY 1;

\echo '== B per week: created / unworked by group (unworked in brackets via second table)'
SELECT wk, count(*) n, count(*) FILTER (WHERE grp LIKE '1%') imp, count(*) FILTER (WHERE grp LIKE '2%') queue, count(*) FILTER (WHERE grp LIKE '3%') left_,
  count(*) FILTER (WHERE grp LIKE '4%') undel, count(*) FILTER (WHERE grp LIKE '5%') cust, count(*) FILTER (WHERE grp LIKE '6%') noacct,
  count(*) FILTER (WHERE grp LIKE '0%') open_, count(*) FILTER (WHERE grp LIKE '0%' AND worked_bus) open_worked,
  round(100.0*avg(worked_bus::int) FILTER (WHERE grp LIKE '0%'),1) open_rate
FROM eda.scope_groups GROUP BY wk ORDER BY wk;

\echo '== C open group: worked rate by cut, pre-drop vs post-drop'
SELECT cut, val, count(*) FILTER (WHERE period='pre-drop') n_b, round(100.0*avg(worked_bus::int) FILTER (WHERE period='pre-drop'),1) r_b,
  count(*) FILTER (WHERE period='post-drop') n_p, round(100.0*avg(worked_bus::int) FILTER (WHERE period='post-drop'),1) r_p
FROM eda.scope_groups g, LATERAL (VALUES
 ('form group', g.form_group), ('priority', g.priority), ('owner region', g.owner_region),
 ('fit tier', coalesce(nullif(g.fit_tier,''),'(unscored)')), ('seniority', coalesce(g.seniority,'(none)')),
 ('weekday', CASE WHEN g.dow>=6 THEN 'Sat/Sun' ELSE 'Mon-Fri' END),
 ('MQL hour (UTC)', CASE WHEN extract(hour FROM g.mql_timestamp)<8 THEN '00-08' WHEN extract(hour FROM g.mql_timestamp)<16 THEN '08-16' ELSE '16-24' END),
 ('product', coalesce(g.product_interest,'n/a'))) x(cut,val)
WHERE g.grp LIKE '0%' GROUP BY 1,2 ORDER BY 1,2;

\echo '== D open group: by owner AD'
SELECT owner_at_mql, count(*) FILTER (WHERE period='pre-drop') n_b, round(100.0*avg(worked_bus::int) FILTER (WHERE period='pre-drop'),1) r_b,
  count(*) FILTER (WHERE period='post-drop') n_p, round(100.0*avg(worked_bus::int) FILTER (WHERE period='post-drop'),1) r_p
FROM eda.scope_groups WHERE grp LIKE '0%' GROUP BY 1 ORDER BY 1;

\echo '== E open group: seller activity logged for unworked vs worked (any AD/AE row in window)'
SELECT period, worked_bus, count(*) n, count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_activity
FROM eda.scope_groups WHERE grp LIKE '0%' GROUP BY 1,2 ORDER BY 1,2;

\echo '== F open group, owner already holding open MQLs: concurrent unworked MQLs per owner at MQL time (load)'
SELECT period, worked_bus, round(avg(load)::numeric,1) avg_open_mqls_same_owner_prev7d FROM (
 SELECT g.period, g.worked_bus, (SELECT count(*) FROM eda.mql_base o WHERE o.owner_at_mql=g.owner_at_mql AND o.mql_timestamp<g.mql_timestamp AND o.mql_timestamp>=g.mql_timestamp-interval '7 days') load
 FROM eda.scope_groups g WHERE g.grp LIKE '0%') z GROUP BY 1,2 ORDER BY 1,2;

\echo '== G open group, newsletter MQLs: monthly count, worked, rate; and first week with 0 worked'
SELECT date_trunc('month', mql_timestamp)::date mon, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) rate,
  count(*) FILTER (WHERE seniority IN ('IC','Manager')) n_ic_mgr
FROM eda.scope_groups WHERE grp LIKE '0%' AND form_group='newsletter' GROUP BY 1 ORDER BY 1;
SELECT wk, count(*) n, sum(worked_bus::int) w FROM eda.scope_groups WHERE grp LIKE '0%' AND form_group='newsletter' AND wk>='2026-07-06' GROUP BY 1 ORDER BY 1;

\echo '== H open group excluding newsletter: pre-drop vs post-drop rate; and newsletter share of the open-group unworked'
SELECT period, count(*) FILTER (WHERE form_group<>'newsletter') n_ex, round(100.0*avg(worked_bus::int) FILTER (WHERE form_group<>'newsletter'),1) r_ex,
  count(*) FILTER (WHERE form_group='newsletter') n_nl, count(*) FILTER (WHERE form_group='newsletter' AND NOT worked_bus) u_nl,
  count(*) FILTER (WHERE NOT worked_bus) u_all
FROM eda.scope_groups WHERE grp LIKE '0%' GROUP BY 1 ORDER BY 1;

\echo '== I newsletter MQLs in other groups (post-drop)'
SELECT grp, count(*) n FROM eda.scope_groups WHERE form_group='newsletter' AND period='post-drop' GROUP BY 1 ORDER BY 1;

\echo '== J newsletter MQL history: do any ever get status changes after 07-13? who/what; and newsletter worked by month by who changed'
SELECT date_trunc('month', mql_timestamp)::date mon, count(*) n, count(first_change_at) any_change, sum(worked_bus::int) w_in_window,
  count(*) FILTER (WHERE first_change_by='ad') by_ad, count(*) FILTER (WHERE first_change_by='ae') by_ae
FROM eda.scope_groups WHERE form_group='newsletter' GROUP BY 1 ORDER BY 1;

\echo '== K newsletter: last in-window worked MQL and first never-worked streak (all newsletter MQLs, any group)'
SELECT max(mql_timestamp) FILTER (WHERE worked_bus) last_worked_mql, min(mql_timestamp) FILTER (WHERE mql_timestamp > (SELECT max(mql_timestamp) FROM eda.mql_base WHERE form_group='newsletter' AND worked_bus)) first_mql_after,
  count(*) FILTER (WHERE mql_timestamp > (SELECT max(mql_timestamp) FROM eda.mql_base WHERE form_group='newsletter' AND worked_bus)) n_after,
  count(*) n_all
FROM eda.mql_base WHERE form_group='newsletter';
\echo '== L newsletter vs other open-group form groups after 2026-07-06: worked'
SELECT form_group, count(*) n, sum(worked_bus::int) w FROM eda.scope_groups WHERE grp LIKE '0%' AND mql_timestamp>='2026-07-06' GROUP BY 1 ORDER BY 1;

\echo '== M monthly MQLs by known group (n / unworked)'
SELECT date_trunc('month', mql_timestamp)::date mon, count(*) n, count(*) FILTER (WHERE NOT worked_bus) unworked,
  count(*) FILTER (WHERE grp LIKE '1%') imp, count(*) FILTER (WHERE grp LIKE '2%') queue, count(*) FILTER (WHERE grp LIKE '3%') left_,
  count(*) FILTER (WHERE grp LIKE '4%') undel, count(*) FILTER (WHERE grp LIKE '5%') cust, count(*) FILTER (WHERE grp LIKE '6%') noacct,
  count(*) FILTER (WHERE grp LIKE '0%') open_, count(*) FILTER (WHERE grp LIKE '0%' AND NOT worked_bus) open_unworked,
  count(*) FILTER (WHERE grp LIKE '0%' AND form_group='newsletter' AND NOT worked_bus) open_newsletter_unworked
FROM eda.scope_groups GROUP BY 1 ORDER BY 1;

\echo '== N no-account contacts: owner/routing reason by month (non-import)'
SELECT date_trunc('month', mql_timestamp)::date mon, count(*) n, count(*) FILTER (WHERE owner_role='System') to_queue,
  count(*) FILTER (WHERE owner_role='AD') to_ad, count(*) FILTER (WHERE routing_reason='contact_country') r_country,
  count(*) FILTER (WHERE routing_reason='no_region_match') r_noregion
FROM eda.scope_groups WHERE account_id IS NULL AND source<>'list_import' GROUP BY 1 ORDER BY 1;

\echo '== O queue (non-import) by month and whether contact has account / country'
SELECT date_trunc('month', mql_timestamp)::date mon, count(*) n, count(*) FILTER (WHERE account_id IS NULL) no_acct, count(*) FILTER (WHERE contact_country IS NULL) no_country,
  count(*) FILTER (WHERE account_id IS NOT NULL) with_acct
FROM eda.scope_groups WHERE owner_role='System' AND source<>'list_import' GROUP BY 1 ORDER BY 1;
