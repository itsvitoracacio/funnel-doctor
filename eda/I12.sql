/* I12 — Notification.
Hypothesis: the alert went to the wrong recipient or channel.
Count rows where recipient <> owner_at_mql, or channel <> '#mql-<owner region lower>' ('#mql-unassigned' for SYS-QUEUE).
Refuted if: zero mismatches. Reconciles to 1,030 alerts. */
SELECT count(*) alerts,
  count(*) FILTER (WHERE alert_recipient <> owner_at_mql) recipient_mismatch,
  count(*) FILTER (WHERE alert_channel <> CASE WHEN owner_at_mql='SYS-QUEUE' THEN '#mql-unassigned' ELSE '#mql-'||lower(owner_region) END) channel_mismatch,
  count(*) FILTER (WHERE alert_recipient <> owner_at_mql OR alert_channel <> CASE WHEN owner_at_mql='SYS-QUEUE' THEN '#mql-unassigned' ELSE '#mql-'||lower(owner_region) END) any_mismatch
FROM eda.mql_base WHERE alert_channel IS NOT NULL;
\echo '== channel x owner region (full cross-tab)'
SELECT alert_channel, coalesce(owner_region,'(queue)') owner_region, count(*) n FROM eda.mql_base WHERE alert_channel IS NOT NULL GROUP BY 1,2 ORDER BY 1,2;
\echo '== notifications rows whose mql_id has no MQL, or recipient not in team'
SELECT count(*) FILTER (WHERE m.mql_id IS NULL) orphan, count(*) FILTER (WHERE t.user_id IS NULL) recipient_not_in_team FROM notifications_log n LEFT JOIN mql_events m USING (mql_id) LEFT JOIN team t ON t.user_id=n.recipient;
