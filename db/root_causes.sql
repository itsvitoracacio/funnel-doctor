/* root_causes — unworked MQLs + never-MQL form fills, flagged by candidate root cause.
Run: psql -d quillon -f db/root_causes.sql

Population (840 = 760 + 80):
  - 760 MQLs not worked in their response window (status still 'MQL' at window end; P1 = 24h, P2 = 5 weekdays, Mon-Fri,
    a Sat/Sun start counts as Monday 00:00; this reproduces weekly_report in 27 of 27 weeks).
    Includes "work logged, status not updated" (still unworked by definition).
  - 80 form submissions that should have been MQLs and have no mql_events row ("never an MQL").
Period: MQL week (Monday start) of mql_timestamp, or of the submission timestamp for never-MQLs. pre = weeks to 2026-08-10, post = from 2026-08-17.

Resolved: 4b excludes contacts with no account (kept in 2a/1b), customer accounts (kept in 4a) and MQLs with logged work (kept in 5). 1b = free-mail contacts, whether they never MQL'd or MQL'd and were routed by contact_country.
Cause 5 and the 4b exclusion count only activity logged on the MQL's own contact: activity on another contact of the same account belongs to that contact's MQL.
3b (alert never sent) = MQLs with no notifications_log row (list imports) that sit in no other cause.
Each root cause is an independent flag (true/false per row). Flags are NOT forced to be exclusive: section 4 lists every overlap.
*/
SET timezone = 'UTC';
CREATE SCHEMA IF NOT EXISTS rc;

-- n weekdays after the date of ts, same time of day (weekend start = Monday 00:00)
CREATE OR REPLACE FUNCTION rc.add_bdays(ts timestamptz, n int) RETURNS timestamptz LANGUAGE sql IMMUTABLE AS $$
  WITH s AS (SELECT CASE extract(isodow FROM ts) WHEN 6 THEN date_trunc('day', ts) + interval '2 days'
                                                  WHEN 7 THEN date_trunc('day', ts) + interval '1 day' ELSE ts END AS t0),
  d AS (SELECT t0, (SELECT g::date FROM generate_series(t0::date + 1, t0::date + 2*n + 3, interval '1 day') g
                    WHERE extract(isodow FROM g) < 6 ORDER BY g OFFSET n - 1 LIMIT 1) AS d1 FROM s)
  SELECT d1 + (t0 - date_trunc('day', t0)) FROM d $$;

-- 1. Every MQL, with window and worked flag
DROP VIEW IF EXISTS rc.flag_long, rc.flags, rc.flags0, rc.population CASCADE;
CREATE VIEW rc.population AS
WITH mq AS (
  SELECT e.mql_id AS item_id, 'MQL' AS item_type, e.contact_id, e.mql_timestamp AS ts, e.trigger_form_id AS form_id,
    CASE e.priority WHEN 'P1' THEN e.mql_timestamp + interval '24 hours' ELSE rc.add_bdays(e.mql_timestamp, 5) END AS window_end,
    e.mql_id
  FROM mql_events e),
worked AS (
  SELECT m.*, EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id = m.mql_id AND h.new_status <> 'MQL'
                      AND h.changed_at <= m.window_end) AS worked
  FROM mq m)
SELECT item_id, item_type, contact_id, ts, form_id, window_end, mql_id
FROM worked WHERE NOT worked
UNION ALL
SELECT fs.submission_id, 'Never an MQL', fs.contact_id, fs."timestamp", fs.form_id, NULL, NULL
FROM form_submissions fs LEFT JOIN mql_events e ON e.trigger_submission_id = fs.submission_id
WHERE e.mql_id IS NULL;

-- 2. One row per unit with one boolean per root cause
CREATE VIEW rc.flags0 AS
SELECT p.item_id, p.item_type, p.contact_id, p.ts, p.form_id,
  CASE WHEN date_trunc('week', p.ts)::date <= '2026-08-10' THEN 'pre' ELSE 'post' END AS period,
  -- 1 MQL creation
  COALESCE(p.item_type = 'Never an MQL' AND p.form_id IN ('frm_demo_v2','frm_contact_v2'), false)           AS rc_1a_v2_forms,
  COALESCE(split_part(c.email,'@',2) IN ('gmail.com','yahoo.com','outlook.com','hotmail.com','proton.me','icloud.com'), false) AS rc_1b_freemail,
  -- 2 Routing
  COALESCE(r.reason = 'no_region_match', false)                                                            AS rc_2a_no_ad_account,
  COALESCE(tc.account_id IS NOT NULL AND p.ts::date >= tc.effective_date AND r.assigned_to = tc.old_ad, false) AS rc_2b_territory,
  -- 3 Notification
  COALESCE(n.delivered IS FALSE, false)                                                                    AS rc_3_slack_emea,
  -- 4 Sales activity
  COALESCE(a.customer_status = 'Customer', false)                                                          AS rc_4a_customer,
  -- 4b low-intent MQLs: tier D / not set (any date) or newsletter from 2026-06-30 14:34:34 UTC; hand-raiser forms excluded;
  -- rows that also meet 2b, 3, 4a, 5 (or have no account) stay in those causes
  COALESCE(p.item_type = 'MQL' AND c.account_id IS NOT NULL AND a.customer_status <> 'Customer'
     AND (COALESCE(a.fit_tier, 'not set') IN ('D','not set') OR (p.form_id = 'frm_newsletter' AND p.ts >= '2026-06-30 14:34:34+00'))
     AND COALESCE(p.form_id,'') NOT LIKE 'frm_demo%' AND COALESCE(p.form_id,'') NOT LIKE 'frm_partner%' AND COALESCE(p.form_id,'') NOT LIKE 'frm_contact%'
     AND COALESCE(r.reason,'') <> 'no_region_match'
     AND COALESCE(n.delivered, true)
     AND NOT COALESCE(tc.account_id IS NOT NULL AND p.ts::date >= tc.effective_date AND r.assigned_to = tc.old_ad, false)
     AND NOT EXISTS (SELECT 1 FROM ad_activity x WHERE x.contact_id = p.contact_id
                     AND x."timestamp" BETWEEN p.ts AND p.window_end), false)                                   AS rc_4b_low_intent,
  -- 5 Status updating: seller activity on the MQL's own contact inside the response window, status never moved
  (p.item_type = 'MQL' AND EXISTS (
     SELECT 1 FROM ad_activity x
     WHERE x.contact_id = p.contact_id AND x."timestamp" BETWEEN p.ts AND p.window_end))                    AS rc_5_work_logged,
  -- context
  (p.item_type = 'MQL' AND n.mql_id IS NULL) AS no_alert,
  c.account_id, a.fit_tier, (c.account_id IS NULL) AS no_account, (c.country IS NULL) AS no_country
FROM rc.population p
JOIN contacts c ON c.contact_id = p.contact_id
LEFT JOIN accounts a ON a.account_id = c.account_id
LEFT JOIN routing_log r ON r.mql_id = p.mql_id
LEFT JOIN notifications_log n ON n.mql_id = p.mql_id
LEFT JOIN territory_changes tc ON tc.account_id = c.account_id;

-- 3. Final flags: adds 3b, which yields to every other cause
CREATE VIEW rc.flags AS
SELECT f.*,
  (f.no_alert AND NOT (f.rc_1a_v2_forms OR f.rc_1b_freemail OR f.rc_2a_no_ad_account OR f.rc_2b_territory OR f.rc_3_slack_emea
                       OR f.rc_4a_customer OR f.rc_4b_low_intent OR f.rc_5_work_logged)) AS rc_3b_no_alert
FROM rc.flags0 f;

-- One row per (item, cause it sits in)
CREATE VIEW rc.flag_long AS
SELECT f.item_id, f.period, v.cause
FROM rc.flags f, LATERAL (VALUES
  ('1a', f.rc_1a_v2_forms), ('1b', f.rc_1b_freemail), ('2a', f.rc_2a_no_ad_account), ('2b', f.rc_2b_territory),
  ('3a', f.rc_3_slack_emea), ('3b', f.rc_3b_no_alert), ('4a', f.rc_4a_customer), ('4b', f.rc_4b_low_intent),
  ('5', f.rc_5_work_logged)) v(cause, hit)
WHERE v.hit;

\echo '== 0. Total (expect 840 = 760 unworked MQLs + 80 never-MQL) and uniqueness'
SELECT count(*) total, count(DISTINCT item_id) distinct_items, count(*) FILTER (WHERE item_type='MQL') unworked_mqls,
  count(*) FILTER (WHERE item_type='Never an MQL') never_mql FROM rc.flags;

\echo '== 1. Count per root cause (independent flags; rows can sit in several)'
SELECT cause, count(*) FILTER (WHERE period='pre') pre, count(*) FILTER (WHERE period='post') post, count(*) total
FROM rc.flag_long GROUP BY cause ORDER BY cause;

\echo '== 2. Rows in 0 / 1 / 2+ root causes (need 0 and 2+ explained)'
SELECT n_causes, count(*) rows, count(*) FILTER (WHERE period='pre') pre, count(*) FILTER (WHERE period='post') post
FROM (SELECT f.item_id, f.period, count(l.cause) n_causes FROM rc.flags f LEFT JOIN rc.flag_long l USING (item_id) GROUP BY 1, 2) t
GROUP BY n_causes ORDER BY n_causes;

\echo '== 3. Overlap matrix (rows flagged by both causes; diagonal = cause total)'
SELECT a.cause, count(*) FILTER (WHERE b.cause='1a') "1a", count(*) FILTER (WHERE b.cause='1b') "1b", count(*) FILTER (WHERE b.cause='2a') "2a",
  count(*) FILTER (WHERE b.cause='2b') "2b", count(*) FILTER (WHERE b.cause='3a') "3a", count(*) FILTER (WHERE b.cause='3b') "3b",
  count(*) FILTER (WHERE b.cause='4a') "4a", count(*) FILTER (WHERE b.cause='4b') "4b", count(*) FILTER (WHERE b.cause='5') "5"
FROM rc.flag_long a JOIN rc.flag_long b USING (item_id) GROUP BY a.cause ORDER BY a.cause;

\echo '== 4. Every combination of causes, with count and period split (the overlaps to decide on)'
SELECT combination, count(*) rows, count(*) FILTER (WHERE period='pre') pre, count(*) FILTER (WHERE period='post') post
FROM (SELECT f.item_id, f.period, COALESCE(string_agg(l.cause, ' + ' ORDER BY l.cause), '(none)') combination
      FROM rc.flags f LEFT JOIN rc.flag_long l USING (item_id) GROUP BY 1, 2) t
GROUP BY combination ORDER BY 2 DESC, 1;

\echo '== 5. Cause 4b by how "not set" is read (no account counts as not set in the flag above)'
SELECT CASE WHEN no_account THEN 'no account' ELSE 'account, tier ' || COALESCE(fit_tier,'not set') END AS what, count(*) rows
FROM rc.flags WHERE rc_4b_low_intent GROUP BY 1 ORDER BY 1;

\echo '== 6. Not explained by any cause (the gap to investigate)'
SELECT item_type, period, CASE WHEN no_account THEN 'no account (free-mail), routed by contact_country' ELSE 'account with AD, routed by territory table' END AS what,
  count(*) rows
FROM rc.flags f
WHERE NOT EXISTS (SELECT 1 FROM rc.flag_long l WHERE l.item_id = f.item_id)
GROUP BY 1,2,3 ORDER BY 1,2,3;
