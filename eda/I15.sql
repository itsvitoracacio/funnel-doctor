/* I15 — Seller action.
Hypothesis: MQLs on customer accounts, or accounts with an open opportunity, are handled by the AE or CSM outside the AD process.
Flags: F_cust customer_status = 'Customer'; F_former customer_status = 'Former Customer'; F_opp = an opportunity of the account created on or before the MQL date with close_date on or after it
(all 68 opportunities are in open stages; close_date read as expected close date).
Refuted if: worked rates match (flagged vs prospects) AND flagged MQLs aren't AE-handled. Reconciles to 1,107 (Prospect 828 + Customer 71 + Former 69 + no account 139). */
\echo '== partition by customer_status (reconcile 1,107)'
SELECT coalesce(customer_status,'(no account)') status, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== by status x period'
SELECT coalesce(customer_status,'(no account)') status, period, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== open opportunity at MQL time (account-level): flagged vs not, among prospects and all'
WITH f AS (SELECT b.*, EXISTS (SELECT 1 FROM opportunities o WHERE o.account_id=b.account_id AND o.created_date<=b.mql_timestamp::date AND o.close_date>=b.mql_timestamp::date) open_opp FROM eda.mql_base b)
SELECT customer_status, open_opp, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM f WHERE account_id IS NOT NULL GROUP BY 1,2 ORDER BY 1,2;
\echo '== any opportunity of the MQL contact itself, created on or before MQL date'
SELECT count(*) mqls_with_contact_opp_before FROM eda.mql_base b WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=b.contact_id AND o.created_date<=b.mql_timestamp::date);
\echo '== who made the changes: share by AE for flagged vs prospect (first change in window)'
SELECT coalesce(customer_status,'(no account)') status, count(*) FILTER (WHERE worked_bus) worked, count(*) FILTER (WHERE worked_bus AND first_change_by='ae') by_ae,
  count(*) FILTER (WHERE worked_bus AND first_change_by='ad') by_ad
FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== Customer MQLs: any status change ever (who, when after MQL), AD/AE activity in window'
SELECT count(*) n, count(*) FILTER (WHERE first_change_at IS NOT NULL) ever_changed, string_agg(DISTINCT first_change_by, ',') by_whom,
  count(*) FILTER (WHERE ad_acts_in_window>0) with_ad_activity, count(*) FILTER (WHERE ae_acts_in_window>0) with_ae_activity, sum(ad_acts_in_window) ad_rows, sum(ae_acts_in_window) ae_rows
FROM eda.mql_base WHERE customer_status='Customer';
\echo '== AE/AD activity in window by status (rows)'
SELECT coalesce(customer_status,'(no account)') status, count(*) n, count(*) FILTER (WHERE ad_acts_in_window>0) with_ad, count(*) FILTER (WHERE ae_acts_in_window>0) with_ae
FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== Customer MQLs by owner: AD-owned? (the AD receives the alert)'
SELECT owner_role, count(*) n FROM eda.mql_base WHERE customer_status='Customer' GROUP BY 1;
\echo '== AE-handled in general: AE first changes in window by account customer_status and whether the AE is the account_owner'
SELECT coalesce(customer_status,'(no account)') status, count(*) ae_first_changes, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=b.mql_id AND h.changed_by_user=b.account_owner)) by_account_owner
FROM eda.mql_base b WHERE worked_bus AND first_change_by='ae' GROUP BY 1 ORDER BY 1;
