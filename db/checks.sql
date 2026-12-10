\pset format aligned
\echo '== duplicate primary keys (expect 0 rows)'
SELECT 'accounts' t, count(*)-count(DISTINCT account_id) d FROM accounts
UNION ALL SELECT 'contacts', count(*)-count(DISTINCT contact_id) FROM contacts
UNION ALL SELECT 'form_submissions', count(*)-count(DISTINCT submission_id) FROM form_submissions
UNION ALL SELECT 'mql_events', count(*)-count(DISTINCT mql_id) FROM mql_events
UNION ALL SELECT 'mql_status_history', count(*)-count(DISTINCT history_id) FROM mql_status_history
UNION ALL SELECT 'routing_log', count(*)-count(DISTINCT routing_id) FROM routing_log
UNION ALL SELECT 'notifications_log', count(*)-count(DISTINCT notification_id) FROM notifications_log
UNION ALL SELECT 'ad_activity', count(*)-count(DISTINCT activity_id) FROM ad_activity
UNION ALL SELECT 'opportunities', count(*)-count(DISTINCT opp_id) FROM opportunities;
\echo '== orphan foreign keys (child rows with no parent)'
SELECT 'mql_events.contact_id' fk, count(*) FROM mql_events m LEFT JOIN contacts c USING (contact_id) WHERE c.contact_id IS NULL
UNION ALL SELECT 'mql_events.trigger_submission_id', count(*) FROM mql_events m LEFT JOIN form_submissions f ON f.submission_id=m.trigger_submission_id WHERE m.trigger_submission_id IS NOT NULL AND f.submission_id IS NULL
UNION ALL SELECT 'form_submissions.contact_id', count(*) FROM form_submissions f LEFT JOIN contacts c USING (contact_id) WHERE c.contact_id IS NULL
UNION ALL SELECT 'form_submissions.campaign_id', count(*) FROM form_submissions f LEFT JOIN campaigns c USING (campaign_id) WHERE f.campaign_id IS NOT NULL AND c.campaign_id IS NULL
UNION ALL SELECT 'contacts.account_id', count(*) FROM contacts c LEFT JOIN accounts a USING (account_id) WHERE c.account_id IS NOT NULL AND a.account_id IS NULL
UNION ALL SELECT 'status_history.mql_id', count(*) FROM mql_status_history h LEFT JOIN mql_events m USING (mql_id) WHERE m.mql_id IS NULL
UNION ALL SELECT 'routing_log.mql_id', count(*) FROM routing_log r LEFT JOIN mql_events m USING (mql_id) WHERE m.mql_id IS NULL
UNION ALL SELECT 'notifications_log.mql_id', count(*) FROM notifications_log n LEFT JOIN mql_events m USING (mql_id) WHERE m.mql_id IS NULL
UNION ALL SELECT 'ad_activity.contact_id', count(*) FROM ad_activity a LEFT JOIN contacts c USING (contact_id) WHERE c.contact_id IS NULL
UNION ALL SELECT 'routing_log.assigned_to', count(*) FROM routing_log r LEFT JOIN team t ON t.user_id=r.assigned_to WHERE r.assigned_to IS NOT NULL AND t.user_id IS NULL
UNION ALL SELECT 'ad_activity.user_id', count(*) FROM ad_activity a LEFT JOIN team t ON t.user_id=a.user_id WHERE t.user_id IS NULL
UNION ALL SELECT 'accounts.ad_owner', count(*) FROM accounts a LEFT JOIN team t ON t.user_id=a.ad_owner WHERE a.ad_owner IS NOT NULL AND t.user_id IS NULL;
\echo '== time ranges'
SELECT 'mql_timestamp' c, min(mql_timestamp), max(mql_timestamp) FROM mql_events
UNION ALL SELECT 'form ts', min("timestamp"), max("timestamp") FROM form_submissions
UNION ALL SELECT 'status changed_at', min(changed_at), max(changed_at) FROM mql_status_history
UNION ALL SELECT 'routing assigned_at', min(assigned_at), max(assigned_at) FROM routing_log
UNION ALL SELECT 'notif sent_at', min(sent_at), max(sent_at) FROM notifications_log
UNION ALL SELECT 'ad_activity', min("timestamp"), max("timestamp") FROM ad_activity;
\echo '== categorical values'
SELECT 'status_today' c, status_today v, count(*) FROM mql_events GROUP BY 2
UNION ALL SELECT 'source', source, count(*) FROM mql_events GROUP BY 2
UNION ALL SELECT 'priority', priority, count(*) FROM mql_events GROUP BY 2
UNION ALL SELECT 'changed_by', changed_by, count(*) FROM mql_status_history GROUP BY 2
UNION ALL SELECT 'notif channel', channel, count(*) FROM notifications_log GROUP BY 2
UNION ALL SELECT 'delivered', delivered::text, count(*) FROM notifications_log GROUP BY 2
UNION ALL SELECT 'notif error', error, count(*) FROM notifications_log GROUP BY 2
UNION ALL SELECT 'assigned_by', assigned_by, count(*) FROM routing_log GROUP BY 2
UNION ALL SELECT 'reason', reason, count(*) FROM routing_log GROUP BY 2
UNION ALL SELECT 'trigger_form', trigger_form_id, count(*) FROM mql_events GROUP BY 2
ORDER BY 1,3 DESC;
\echo '== MQLs vs related tables'
SELECT count(*) mqls,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM notifications_log n WHERE n.mql_id=m.mql_id)) no_notification,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM routing_log r WHERE r.mql_id=m.mql_id)) no_routing,
  count(*) FILTER (WHERE owner_at_mql IS NULL) null_owner_at_mql,
  count(*) FILTER (WHERE trigger_submission_id IS NULL) no_trigger_submission
FROM mql_events m;
