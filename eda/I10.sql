/* I10 (reported jointly with I1) — Notification.
Hypothesis: no alert was sent (list imports).
Refuted if: any form MQL lacks an alert (pre-check: exactly the 77 imports lack one).
Reconciles to 1,107 MQLs. */
\echo '== alert presence by source'
SELECT source, alert_channel IS NOT NULL has_alert, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base GROUP BY 1,2 ORDER BY 1,2;
\echo '== no-alert MQLs that are not imports (expect 0), imports that have an alert (expect 0)'
SELECT count(*) FILTER (WHERE alert_channel IS NULL AND source<>'list_import') form_without_alert,
       count(*) FILTER (WHERE alert_channel IS NOT NULL AND source='list_import') import_with_alert,
       count(*) FILTER (WHERE alert_channel IS NULL) no_alert_total, count(*) total
FROM eda.mql_base;
\echo '== notifications rows per MQL (expect <=1)'
SELECT count(*) mqls_with_gt1 FROM (SELECT mql_id FROM notifications_log GROUP BY 1 HAVING count(*)>1) x;
