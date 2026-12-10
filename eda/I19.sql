/* I19 — Seller action (exploratory in origin; plan hypothesis).
Hypothesis: newsletter MQLs stopped being worked after 2026-06-30 for a reason not visible in routing or alerts (outside the changelog).
Cutoff: newsletter MQLs created at or after 2026-06-30 14:34:34 UTC (M00639, the first unworked newsletter MQL in the final stretch); last worked newsletter MQL was created 2026-06-30 11:45:13 (M00638).
Refuted if: >= 10% of newsletter MQLs after the cutoff are worked in the window, OR other form groups drop equally in the same weeks. Reconciles to 270 newsletter MQLs. */
\echo '== cutoff: last worked newsletter MQL (by creation), first newsletter MQL after it, count after cutoff'
SELECT (SELECT max(mql_timestamp) FROM eda.mql_base WHERE form_group='newsletter' AND worked_bus) last_worked_created,
  (SELECT max(first_change_at) FROM eda.mql_base WHERE form_group='newsletter' AND worked_bus) last_worked_change_at,
  (SELECT count(*) FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp >= '2026-06-30 14:34:34+00') n_after,
  (SELECT count(*) FILTER (WHERE worked_bus) FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp >= '2026-06-30 14:34:34+00') worked_after,
  (SELECT count(*) FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp < '2026-06-30 14:34:34+00') n_before,
  (SELECT count(*) FILTER (WHERE worked_bus) FROM eda.mql_base WHERE form_group='newsletter' AND mql_timestamp < '2026-06-30 14:34:34+00') worked_before;
\echo '== newsletter weekly from 2026-04-01: n, worked, rate'
SELECT wk, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM eda.mql_base WHERE form_group='newsletter' GROUP BY 1 ORDER BY 1;
\echo '== other form groups, same weeks: worked rate before vs after cutoff (form MQLs, excl import)'
SELECT form_group, mql_timestamp >= '2026-06-30 14:34:34+00' after_cutoff, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE source<>'list_import' GROUP BY 1,2 ORDER BY 1,2;
\echo '== other form groups by month (rate) to compare timing of drops'
SELECT form_group, to_char(date_trunc('month',mql_timestamp),'YYYY-MM') AS mth, count(*) n, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE source<>'list_import' AND form_group<>'newsletter' GROUP BY 1,2 ORDER BY 1,2;
\echo '== newsletter attributes before vs after: owner role/active, alert channel, delivered, delay (min), source, page, campaign, priority, account, country'
WITH n AS (SELECT b.*, fs.source AS sub_source, fs.page, (b.mql_timestamp >= '2026-06-30 14:34:34+00') after_cutoff FROM eda.mql_base b JOIN form_submissions fs ON fs.submission_id=b.trigger_submission_id WHERE b.form_group='newsletter')
SELECT after_cutoff, count(*) n,
  count(*) FILTER (WHERE owner_role='AD') ad_owned, count(*) FILTER (WHERE owner_role='System') queue, count(*) FILTER (WHERE owner_active IS FALSE) departed,
  count(*) FILTER (WHERE alert_delivered) delivered, count(*) FILTER (WHERE alert_delivered IS FALSE) undelivered,
  round(avg(extract(epoch FROM alert_sent_at-mql_timestamp)/60)::numeric,1) delay_min,
  count(*) FILTER (WHERE sub_source='email') src_email, count(*) FILTER (WHERE sub_source='organic_search') src_organic, count(*) FILTER (WHERE sub_source='direct') src_direct, count(*) FILTER (WHERE sub_source NOT IN ('email','organic_search','direct')) src_other,
  count(*) FILTER (WHERE page='/newsletter') page_newsletter, count(*) FILTER (WHERE campaign_id='C101') c101, count(*) FILTER (WHERE campaign_id IS NULL) no_campaign,
  count(*) FILTER (WHERE priority='P1') p1, count(*) FILTER (WHERE account_id IS NULL) no_account, count(*) FILTER (WHERE contact_country IS NULL) no_country,
  count(*) FILTER (WHERE customer_status='Customer') cust
FROM n GROUP BY 1 ORDER BY 1;
\echo '== newsletter MQLs: owner region, before vs after'
SELECT mql_timestamp >= '2026-06-30 14:34:34+00' after_cutoff, coalesce(owner_region,'(queue)') region, count(*) n, sum(worked_bus::int) w
FROM eda.mql_base WHERE form_group='newsletter' GROUP BY 1,2 ORDER BY 1,2;
\echo '== newsletter worked count per AD, before vs after cutoff (top rows)'
SELECT owner_at_mql, count(*) FILTER (WHERE mql_timestamp < '2026-06-30 14:34:34+00') n_before, count(*) FILTER (WHERE mql_timestamp < '2026-06-30 14:34:34+00' AND worked_bus) w_before,
  count(*) FILTER (WHERE mql_timestamp >= '2026-06-30 14:34:34+00') n_after, count(*) FILTER (WHERE mql_timestamp >= '2026-06-30 14:34:34+00' AND worked_bus) w_after
FROM eda.mql_base WHERE form_group='newsletter' GROUP BY 1 ORDER BY 2 DESC;
\echo '== the same ADs: non-newsletter worked rate after cutoff (do they still work other MQLs?)'
SELECT owner_at_mql, count(*) n_after_other, sum(worked_bus::int) w_after_other FROM eda.mql_base
WHERE form_group NOT IN ('newsletter','list import') AND mql_timestamp >= '2026-06-30 14:34:34+00' AND owner_role='AD' GROUP BY 1 ORDER BY 2 DESC;
\echo '== any status change on newsletter MQLs after the cutoff, and by whom (any time)'
SELECT h.changed_by, h.new_status, count(*) n, min(extract(epoch FROM h.changed_at-b.mql_timestamp)/86400)::numeric(5,1) min_days, max(extract(epoch FROM h.changed_at-b.mql_timestamp)/86400)::numeric(5,1) max_days
FROM eda.mql_base b JOIN mql_status_history h USING (mql_id) WHERE b.form_group='newsletter' AND b.mql_timestamp >= '2026-06-30 14:34:34+00' AND h.new_status<>'MQL' GROUP BY 1,2;
\echo '== newsletter status changes by month of change (all time): by whom, new status'
SELECT to_char(date_trunc('month',h.changed_at),'YYYY-MM') AS mth, h.changed_by, h.new_status, count(*) n
FROM eda.mql_base b JOIN mql_status_history h USING (mql_id) WHERE b.form_group='newsletter' AND h.new_status<>'MQL' GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== newsletter worked with new_status Disqualified vs accepted etc. before cutoff'
SELECT first_change_by, first_change_status, count(*) FROM eda.mql_base WHERE form_group='newsletter' AND worked_bus GROUP BY 1,2 ORDER BY 1,2;
\echo '== ad_activity on newsletter contacts in window, before vs after cutoff'
SELECT mql_timestamp >= '2026-06-30 14:34:34+00' after_cutoff, count(*) n, count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_act
FROM eda.mql_base WHERE form_group='newsletter' GROUP BY 1 ORDER BY 1;
