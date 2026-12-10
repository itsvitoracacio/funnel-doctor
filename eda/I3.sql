/* I3 — Creation.
Hypothesis: Beacon MQLs (since 2026-08-14) fall outside what ADs prioritize.
Refuted if: Beacon vs Sentinel worked rates (same weeks) are within 5 pts.
Beacon flag: product_interest='Beacon' (trigger submission) OR trigger_form_id='frm_gated_beacon_brief'.
Webinar and import MQLs have no product (n/a). Reconciles to 1,107. */
\echo '== product flag counts (reconcile 1,107)'
WITH f AS (SELECT *, CASE WHEN product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief' THEN 'Beacon'
                          WHEN product_interest='Sentinel' THEN 'Sentinel' ELSE 'n/a' END prod FROM eda.mql_base)
SELECT prod, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM f GROUP BY 1 ORDER BY 1;
\echo '== Beacon vs Sentinel in the same weeks (MQL weeks >= 2026-08-10), form MQLs with known product'
WITH f AS (SELECT *, CASE WHEN product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief' THEN 'Beacon'
                          WHEN product_interest='Sentinel' THEN 'Sentinel' ELSE 'n/a' END prod FROM eda.mql_base)
SELECT prod, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM f
WHERE mql_timestamp >= '2026-08-14' AND prod<>'n/a' GROUP BY 1 ORDER BY 1;
\echo '== same, by form group (Beacon vs Sentinel since launch)'
WITH f AS (SELECT *, CASE WHEN product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief' THEN 'Beacon'
                          WHEN product_interest='Sentinel' THEN 'Sentinel' ELSE 'n/a' END prod FROM eda.mql_base)
SELECT form_group, prod, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM f
WHERE mql_timestamp >= '2026-08-14' AND prod<>'n/a' GROUP BY 1,2 ORDER BY 1,2;
\echo '== Beacon vs Sentinel since launch, excluding EMEA-owned (alerts undelivered) and queue, and newsletter n/a'
WITH f AS (SELECT *, CASE WHEN product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief' THEN 'Beacon'
                          WHEN product_interest='Sentinel' THEN 'Sentinel' ELSE 'n/a' END prod FROM eda.mql_base)
SELECT prod, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct FROM f
WHERE mql_timestamp >= '2026-08-14' AND prod<>'n/a' AND owner_region IS DISTINCT FROM 'EMEA' AND owner_at_mql<>'SYS-QUEUE'
  AND owner_active GROUP BY 1 ORDER BY 1;
\echo '== Beacon share of volume by week'
WITH f AS (SELECT *, (product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief') bc FROM eda.mql_base)
SELECT wk, count(*) n, count(*) FILTER (WHERE bc) beacon, round(100.0*avg(bc::int),1) share, count(*) FILTER (WHERE bc AND worked_bus) beacon_worked
FROM f WHERE wk>='2026-08-10' GROUP BY 1 ORDER BY 1;
\echo '== Beacon MQL owners by region (since launch)'
SELECT owner_region, owner_at_mql='SYS-QUEUE' queue, count(*) n, sum(worked_bus::int) w
FROM eda.mql_base WHERE product_interest='Beacon' OR trigger_form_id='frm_gated_beacon_brief' GROUP BY 1,2 ORDER BY 1,2;
