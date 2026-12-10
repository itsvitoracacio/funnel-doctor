/* I9 — Notification.
Hypothesis: Slack alerts weren't delivered (61 EMEA, from 2026-08-18).
Flag: notifications_log.delivered = false. EMEA = alert channel #mql-emea (owner region EMEA shown alongside).
Refuted if: flagged worked rate is within 5 pts of delivered. If non-EMEA regions show the same drop, it is not the only cause.
Reconciles to 1,030 alerted MQLs (77 imports have no alert) and 1,107 overall. */
\echo '== alert delivery: delivered x channel (1,030 alerts)'
SELECT alert_channel, alert_delivered, count(*) n, min(mql_timestamp)::date first_d, max(mql_timestamp)::date last_d, sum(worked_bus::int) worked,
  round(100.0*avg(worked_bus::int),1) pct, count(DISTINCT alert_error) errs, max(alert_error) err
FROM eda.mql_base WHERE alert_channel IS NOT NULL GROUP BY 1,2 ORDER BY 1,2;
\echo '== every #mql-emea alert after 2026-08-17 (by alert sent_at): n, delivered'
SELECT count(*) n, count(*) FILTER (WHERE delivered) delivered, count(*) FILTER (WHERE NOT delivered) undelivered, min(sent_at)::date first_d, max(sent_at)::date last_d
FROM notifications_log WHERE channel='#mql-emea' AND sent_at >= '2026-08-18';
\echo '== last delivered #mql-emea alert, first undelivered'
SELECT max(sent_at) FILTER (WHERE delivered) last_delivered, min(sent_at) FILTER (WHERE NOT delivered) first_undelivered FROM notifications_log WHERE channel='#mql-emea';
\echo '== EMEA-channel MQLs: before 2026-08-18 (delivered) vs after (undelivered)'
SELECT mql_timestamp >= '2026-08-18' after_0818, alert_delivered, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE alert_channel='#mql-emea' GROUP BY 1,2 ORDER BY 1,2;
\echo '== same weeks (MQL created >= 2026-08-18): flagged vs delivered non-EMEA alerts (real ADs)'
SELECT CASE WHEN alert_channel='#mql-emea' THEN 'EMEA undelivered' WHEN alert_channel='#mql-unassigned' THEN 'queue' ELSE 'other regions delivered' END grp,
  count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE mql_timestamp>='2026-08-18' AND alert_channel IS NOT NULL GROUP BY 1 ORDER BY 1;
\echo '== other regions delivered, same weeks, excluding inactive owners and customers (cleaner control)'
SELECT count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE mql_timestamp>='2026-08-18' AND alert_channel IN ('#mql-na','#mql-apac','#mql-latam') AND owner_active AND customer_status IS DISTINCT FROM 'Customer';
\echo '== worked rate by alert channel region (owner region), pre-drop vs post-drop, all MQLs with alert (non-queue)'
SELECT owner_region, period, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base WHERE owner_region IS NOT NULL GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== non-EMEA regions alone: pre-drop vs post-drop (owner region, real ADs)'
SELECT period, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE owner_region IN ('NA','APAC','LATAM') GROUP BY 1 ORDER BY 1 DESC;
\echo '== non-EMEA regions alone, excluding newsletter, inactive owners, customers'
SELECT period, count(*) n, sum(worked_bus::int) worked, round(100.0*avg(worked_bus::int),1) pct
FROM eda.mql_base WHERE owner_region IN ('NA','APAC','LATAM') AND form_group<>'newsletter' AND owner_active AND customer_status IS DISTINCT FROM 'Customer' AND source<>'list_import' GROUP BY 1 ORDER BY 1 DESC;
\echo '== EMEA weekly: created, worked (owner region EMEA)'
SELECT wk, count(*) n, sum(worked_bus::int) worked, count(*) FILTER (WHERE alert_delivered IS FALSE) undelivered FROM eda.mql_base WHERE owner_region='EMEA' AND wk>='2026-07-20' GROUP BY 1 ORDER BY 1;
\echo '== EMEA-owned MQLs created 2026-08-03 .. 08-17 (before archive): delivered, worked'
SELECT alert_delivered, count(*) n, sum(worked_bus::int) worked FROM eda.mql_base WHERE owner_region='EMEA' AND mql_timestamp BETWEEN '2026-08-03' AND '2026-08-18' GROUP BY 1;
\echo '== EMEA worked count in window for MQLs created after 08-18 (any changes at all, ever)'
SELECT count(*) n, count(*) FILTER (WHERE first_change_at IS NOT NULL) ever_changed, count(*) FILTER (WHERE worked_bus) worked
FROM eda.mql_base WHERE alert_channel='#mql-emea' AND NOT alert_delivered;
\echo '== EMEA share of the drop: post-drop rate with EMEA at its pre-drop rate (owner region EMEA, all EMEA owners)'
WITH r AS (SELECT period, owner_region='EMEA' emea, count(*) n, sum(worked_bus::int) w FROM eda.mql_base GROUP BY 1,2),
pre AS (SELECT w::numeric/n rate FROM r WHERE period='pre-drop' AND emea),
post AS (SELECT n, w FROM r WHERE period='post-drop' AND emea),
tot AS (SELECT sum(n) n, sum(w) w FROM r WHERE period='post-drop'),
totpre AS (SELECT sum(n) n, sum(w) w FROM r WHERE period='pre-drop')
SELECT round(100.0*(SELECT w FROM totpre)/(SELECT n FROM totpre),1) pre_rate,
       round(100.0*(SELECT w FROM tot)/(SELECT n FROM tot),1) post_actual,
       round(100.0*((SELECT w FROM tot) - (SELECT w FROM post) + (SELECT rate FROM pre)*(SELECT n FROM post))/(SELECT n FROM tot),1) post_if_emea_at_pre_rate;
