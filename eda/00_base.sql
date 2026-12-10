/* 00_base — eda.mql_base: one row per MQL (1,107). Headline window = V2 business (see results.md).
Reconciles to 1,107 rows. Webinar submissions carry the webinar date in product_interest (not a product):
mapped to product_interest = NULL ('n/a (webinar)' in cuts); list imports have no submission.
*/
CREATE SCHEMA IF NOT EXISTS eda;
SET timezone = 'UTC';
DROP TABLE IF EXISTS eda.mql_base CASCADE;
CREATE TABLE eda.mql_base AS
WITH fc AS (SELECT * FROM eda.first_change)
SELECT
  e.mql_id, e.contact_id, e.mql_timestamp, e.source, e.priority, e.status_today,
  e.trigger_form_id, e.trigger_submission_id, e.owner_at_mql, e.current_owner,
  ot.role AS owner_role, ot.region AS owner_region, ot.active AS owner_active, ot.end_date AS owner_end_date,
  r.reason AS routing_reason, r.assigned_at,
  c.country AS contact_country, c.account_id,
  a.region AS account_region, a.fit_tier, a.customer_status, a.ad_owner AS account_ad_owner_now, a.account_owner,
  CASE WHEN tc.account_id IS NOT NULL THEN CASE WHEN e.mql_timestamp::date < tc.effective_date THEN tc.old_ad ELSE tc.new_ad END
       ELSE a.ad_owner END AS account_ad_asof,
  CASE WHEN e.trigger_form_id IS NULL THEN 'list import'
       WHEN e.trigger_form_id LIKE 'frm_demo%' OR e.trigger_form_id LIKE 'frm_partner%' OR e.trigger_form_id LIKE 'frm_contact%' THEN 'hand-raiser'
       WHEN e.trigger_form_id LIKE 'frm_gated%' THEN 'gated'
       WHEN e.trigger_form_id = 'frm_webinar_reg' THEN 'webinar'
       WHEN e.trigger_form_id = 'frm_newsletter' THEN 'newsletter' END AS form_group,
  fs.campaign_id,
  CASE WHEN fs.product_interest IN ('Sentinel','Beacon') THEN fs.product_interest END AS product_interest,
  n.channel AS alert_channel, n.recipient AS alert_recipient, n.sent_at AS alert_sent_at, n.delivered AS alert_delivered, n.error AS alert_error,
  CASE e.priority WHEN 'P1' THEN e.mql_timestamp + interval '24 hours' ELSE eda.add_bdays(e.mql_timestamp, 5) END AS window_end_bus,
  e.mql_timestamp + CASE e.priority WHEN 'P1' THEN interval '24 hours' ELSE interval '120 hours' END AS window_end_cal,
  fc.changed_at AS first_change_at, fc.changed_by AS first_change_by, fc.new_status AS first_change_status,
  date_trunc('week', e.mql_timestamp)::date AS wk,
  eda.period(date_trunc('week', e.mql_timestamp)::date) AS period
FROM mql_events e
JOIN routing_log r USING (mql_id)
JOIN team ot ON ot.user_id = e.owner_at_mql
JOIN contacts c ON c.contact_id = e.contact_id
LEFT JOIN accounts a ON a.account_id = c.account_id
LEFT JOIN territory_changes tc ON tc.account_id = c.account_id
LEFT JOIN form_submissions fs ON fs.submission_id = e.trigger_submission_id
LEFT JOIN notifications_log n ON n.mql_id = e.mql_id
LEFT JOIN fc ON fc.mql_id = e.mql_id;

ALTER TABLE eda.mql_base ADD COLUMN worked_bus boolean, ADD COLUMN worked_cal boolean,
  ADD COLUMN ad_acts_in_window int, ADD COLUMN ae_acts_in_window int;
UPDATE eda.mql_base b SET
  worked_bus = COALESCE(b.first_change_at <= b.window_end_bus, false),
  worked_cal = COALESCE(b.first_change_at <= b.window_end_cal, false),
  ad_acts_in_window = (SELECT count(*) FROM ad_activity x JOIN team t ON t.user_id=x.user_id AND t.role='AD'
                       WHERE x.contact_id=b.contact_id AND x."timestamp" BETWEEN b.mql_timestamp AND b.window_end_bus),
  ae_acts_in_window = (SELECT count(*) FROM ad_activity x JOIN team t ON t.user_id=x.user_id AND t.role='AE'
                       WHERE x.contact_id=b.contact_id AND x."timestamp" BETWEEN b.mql_timestamp AND b.window_end_bus);
ALTER TABLE eda.mql_base ADD PRIMARY KEY (mql_id);

\echo '== reconcile: rows, worked (bus/cal), pre-drop/post-drop'
SELECT count(*) n, count(DISTINCT mql_id) d, sum(worked_bus::int) w_bus, sum(worked_cal::int) w_cal,
  count(*) FILTER (WHERE period='pre-drop') pre, count(*) FILTER (WHERE period='post-drop') post
FROM eda.mql_base;
