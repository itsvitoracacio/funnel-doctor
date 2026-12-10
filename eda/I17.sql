/* I17 — Status recording.
Hypothesis: the AD worked the lead but never updated the status.
For each unworked MQL: ad_activity rows for the contact (or account) by an AD or AE between mql_timestamp and window end, by type; also after window end (through pull date).
Refuted if: under 5% of unworked MQLs have in-window activity. Reconciles to X = 760 unworked.
ad_activity has 379 rows; absence is weak evidence. */
\echo '== unworked MQLs with seller activity: contact-level, account-level (any contact of the account), in window and after window'
WITH u AS (SELECT * FROM eda.mql_base WHERE NOT worked_bus),
x AS (SELECT u.mql_id, u.period, u.window_end_bus,
  EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=u.contact_id AND a."timestamp" BETWEEN u.mql_timestamp AND u.window_end_bus) c_in,
  EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=u.contact_id AND a."timestamp" > u.window_end_bus) c_after,
  EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=u.contact_id AND a."timestamp" < u.mql_timestamp) c_before,
  EXISTS (SELECT 1 FROM ad_activity a WHERE a.account_id IS NOT NULL AND a.account_id=u.account_id AND a."timestamp" BETWEEN u.mql_timestamp AND u.window_end_bus) a_in
 FROM u)
SELECT count(*) unworked, count(*) FILTER (WHERE c_in) contact_in_window, round(100.0*count(*) FILTER (WHERE c_in)/count(*),1) pct_contact_in,
  count(*) FILTER (WHERE c_in OR a_in) contact_or_account_in_window, round(100.0*count(*) FILTER (WHERE c_in OR a_in)/count(*),1) pct_either_in,
  count(*) FILTER (WHERE c_after) contact_after_window, count(*) FILTER (WHERE c_before) contact_before_mql
FROM x;
\echo '== same by period'
SELECT period, count(*) unworked, count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_act_in_window,
  round(100.0*count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0)/count(*),1) pct
FROM eda.mql_base WHERE NOT worked_bus GROUP BY 1 ORDER BY 1 DESC;
\echo '== activity in window for worked vs unworked (baseline: how often activity accompanies a status change)'
SELECT worked_bus, count(*) n, count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_act, round(100.0*avg((ad_acts_in_window+ae_acts_in_window>0)::int),1) pct
FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== unworked with in-window activity: by activity type and user role (rows, MQLs)'
SELECT t.role, a.type, count(*) activity_rows, count(DISTINCT b.mql_id) mqls
FROM eda.mql_base b JOIN ad_activity a ON a.contact_id=b.contact_id AND a."timestamp" BETWEEN b.mql_timestamp AND b.window_end_bus JOIN team t ON t.user_id=a.user_id
WHERE NOT b.worked_bus GROUP BY 1,2 ORDER BY 1,2;
\echo '== unworked with in-window activity: who has it (owner role, customer status, form group, import)'
SELECT coalesce(customer_status,'(no account)') status, owner_role, form_group, count(*) n_unworked, count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0) with_act
FROM eda.mql_base WHERE NOT worked_bus GROUP BY 1,2,3 HAVING count(*) FILTER (WHERE ad_acts_in_window+ae_acts_in_window>0)>0 ORDER BY 5 DESC;
\echo '== activity by the MQL owner vs another seller (unworked MQLs with in-window activity)'
SELECT count(*) mqls, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=b.contact_id AND a."timestamp" BETWEEN b.mql_timestamp AND b.window_end_bus AND a.user_id=b.owner_at_mql)) by_owner,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=b.contact_id AND a."timestamp" BETWEEN b.mql_timestamp AND b.window_end_bus AND a.user_id<>b.owner_at_mql)) by_other
FROM eda.mql_base b WHERE NOT b.worked_bus AND b.ad_acts_in_window+b.ae_acts_in_window>0;
\echo '== activity within window but the MQL changed status later (late) vs never'
SELECT first_change_at IS NOT NULL ever_changed, count(*) n FROM eda.mql_base WHERE NOT worked_bus AND ad_acts_in_window+ae_acts_in_window>0 GROUP BY 1;
\echo '== activity rows total in pull window; rows with contact not in any MQL'
SELECT count(*) rows, count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM eda.mql_base b WHERE b.contact_id=a.contact_id)) contact_no_mql FROM ad_activity a;
