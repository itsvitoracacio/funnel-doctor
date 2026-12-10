/* I13 — Notification.
Hypothesis: current_owner changed after the MQL and the new owner wasn't alerted.
Count MQLs with current_owner <> owner_at_mql. Refuted if zero (pre-check 0 of 1,107).
Also: whether any MQL owned by an AD who left was ever reassigned (routing_log has one row per MQL). Reconciles to 1,107. */
SELECT count(*) mqls, count(*) FILTER (WHERE current_owner <> owner_at_mql) owner_changed,
  count(*) FILTER (WHERE owner_active IS FALSE) owned_by_departed_ad,
  count(*) FILTER (WHERE owner_active IS FALSE AND current_owner = owner_at_mql) departed_still_owner
FROM eda.mql_base;
\echo '== routing rows per MQL (expect exactly 1) and assigned_by values'
SELECT count(*) rows, count(DISTINCT mql_id) mqls, string_agg(DISTINCT assigned_by, ', ') assigned_by FROM routing_log;
