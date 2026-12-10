/* I6 — Routing.
Hypothesis: the 2026-09-01 territory changes weren't applied to routing.
Scope: MQLs of the 30 accounts in territory_changes whose window end is on or after effective_date (2026-09-01); also all MQLs of these accounts for context.
Compare owner_at_mql (= routing_log.assigned_to) with old_ad and new_ad; compare accounts.ad_owner with new_ad.
Refuted if: no such MQL is routed to the old AD. Reconciles to the MQL count of the 30 accounts. */
\echo '== accounts: ad_owner now vs new_ad / old_ad'
SELECT count(*) accounts, count(*) FILTER (WHERE a.ad_owner=t.new_ad) ad_owner_is_new, count(*) FILTER (WHERE a.ad_owner=t.old_ad) ad_owner_is_old,
  count(*) FILTER (WHERE a.ad_owner NOT IN (t.new_ad,t.old_ad)) other
FROM territory_changes t JOIN accounts a USING (account_id);
\echo '== MQLs of the 30 accounts: all, and those with window end >= effective_date'
SELECT count(*) mqls_all, count(*) FILTER (WHERE b.window_end_bus::date >= t.effective_date) window_crosses_eff,
  count(*) FILTER (WHERE b.mql_timestamp::date >= t.effective_date) created_on_or_after_eff
FROM eda.mql_base b JOIN territory_changes t USING (account_id);
\echo '== routing of in-scope MQLs (window end >= effective): assigned to old / new / other, by created before/after effective_date'
SELECT b.mql_timestamp::date >= t.effective_date created_after_eff,
  CASE WHEN b.owner_at_mql=t.old_ad THEN 'old_ad' WHEN b.owner_at_mql=t.new_ad THEN 'new_ad' ELSE 'other' END routed_to,
  count(*) n, sum(b.worked_bus::int) worked, round(100.0*avg(b.worked_bus::int),1) pct
FROM eda.mql_base b JOIN territory_changes t USING (account_id) WHERE b.window_end_bus::date >= t.effective_date
GROUP BY 1,2 ORDER BY 1,2;
\echo '== all MQLs of the 30 accounts created on or after effective date (routed to?)'
SELECT b.mql_timestamp::date, b.mql_id, b.owner_at_mql, t.old_ad, t.new_ad, b.routing_reason, b.worked_bus, b.alert_delivered
FROM eda.mql_base b JOIN territory_changes t USING (account_id) WHERE b.mql_timestamp::date >= t.effective_date ORDER BY 1;
\echo '== MQLs of old-AD-owned accounts (all) by owner and period: how were they owned before the change'
SELECT t.old_ad, b.owner_at_mql=t.old_ad owner_is_old_ad, b.period, count(*) n, sum(b.worked_bus::int) worked
FROM eda.mql_base b JOIN territory_changes t USING (account_id) GROUP BY 1,2,3 ORDER BY 1,2,3;
