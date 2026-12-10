/* I7 — Routing.
Hypothesis: the assigned AD isn't the account's AD (as of MQL date) or isn't in the contact's region.
Account AD as of date = old_ad before effective_date, new_ad on/after (territory_changes), else accounts.ad_owner (eda.mql_base.account_ad_asof).
Flag A: owner <> account AD as of date (MQLs with an account and a real owner). Flag B: owner region <> account region.
Refuted if: no mismatch, or flagged worked rate is not lower than matched. Reconciles to 1,107 (account holders + no-account). */
\echo '== partition (reconcile 1,107): no account / account+queue owner / account+AD owner'
SELECT CASE WHEN account_id IS NULL THEN '1 no account' WHEN owner_at_mql='SYS-QUEUE' THEN '2 account, queue owner' ELSE '3 account, AD owner' END grp,
  count(*) n, sum(worked_bus::int) worked FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== account + AD owner (1,00x): matches account AD as of date? by reason'
SELECT routing_reason, owner_at_mql=account_ad_asof owner_is_account_ad, owner_region=account_region same_region, count(*) n, sum(worked_bus::int) worked,
  round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE account_id IS NOT NULL AND owner_at_mql<>'SYS-QUEUE' GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== flagged (owner <> account AD as of date) vs matched, by period'
SELECT period, owner_at_mql=account_ad_asof matched, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base WHERE account_id IS NOT NULL AND owner_at_mql<>'SYS-QUEUE' GROUP BY 1,2 ORDER BY 1 DESC,2;
\echo '== mismatching MQLs: owner, account AD as of date, account region, owner region, reason, date'
SELECT mql_timestamp::date d, mql_id, owner_at_mql, account_ad_asof, owner_region, account_region, routing_reason, worked_bus
FROM eda.mql_base WHERE account_id IS NOT NULL AND owner_at_mql<>'SYS-QUEUE' AND owner_at_mql<>account_ad_asof ORDER BY 1 LIMIT 40;
\echo '== queue-owned MQLs with an account: account region and AD as of date'
SELECT routing_reason, count(*) n, count(*) FILTER (WHERE account_ad_asof IS NOT NULL) acct_has_ad, sum(worked_bus::int) worked
FROM eda.mql_base WHERE account_id IS NOT NULL AND owner_at_mql='SYS-QUEUE' GROUP BY 1;
\echo '== region of the contact country vs owner region (no-account MQLs, real owner): by reason'
SELECT routing_reason, count(*) n, sum(worked_bus::int) worked FROM eda.mql_base WHERE account_id IS NULL AND owner_at_mql<>'SYS-QUEUE' GROUP BY 1;
\echo '== inactive owners (ADs who left) vs account AD as of date: owner is account AD?'
SELECT owner_active, owner_at_mql=account_ad_asof owner_is_account_ad, count(*) n FROM eda.mql_base WHERE account_id IS NOT NULL AND owner_at_mql<>'SYS-QUEUE' GROUP BY 1,2 ORDER BY 1,2;
