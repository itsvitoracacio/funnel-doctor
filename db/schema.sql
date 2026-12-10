-- Quillon take-home: typed tables. Keys are added after load by constraints.sql.
SET timezone = 'UTC';
DROP TABLE IF EXISTS accounts, contacts, form_submissions, mql_events, mql_status_history, routing_log,
  notifications_log, ad_activity, campaigns, opportunities, team, territory_changes,
  marketing_ops_changelog, weekly_report CASCADE;

CREATE TABLE accounts (account_id text, account_name text, domain text, segment text, region text, country text,
  employee_band text, fit_tier text, customer_status text, products_owned text, renewal_date date,
  account_owner text, ad_owner text, cs_owner text);
CREATE TABLE contacts (contact_id text, account_id text, first_name text, last_name text, email text, country text,
  title text, seniority text, function text, created_date date, lifecycle_stage text);
CREATE TABLE form_submissions (submission_id text, contact_id text, "timestamp" timestamptz, form_id text,
  form_name text, page text, campaign_id text, source text, product_interest text);
CREATE TABLE mql_events (mql_id text, contact_id text, mql_timestamp timestamptz, trigger_form_id text,
  trigger_submission_id text, source text, owner_at_mql text, current_owner text, priority text, status_today text);
CREATE TABLE mql_status_history (history_id text, mql_id text, changed_at timestamptz, old_status text,
  new_status text, changed_by text, changed_by_user text, note text);
CREATE TABLE routing_log (routing_id text, mql_id text, assigned_at timestamptz, assigned_to text,
  assigned_by text, reason text);
CREATE TABLE notifications_log (notification_id text, mql_id text, channel text, recipient text,
  sent_at timestamptz, delivered boolean, error text);
CREATE TABLE ad_activity (activity_id text, contact_id text, account_id text, "timestamp" timestamptz,
  type text, user_id text);
CREATE TABLE campaigns (campaign_id text, name text, type text, channel text, product text, region text,
  start_date date, end_date date, spend_usd numeric, location text);
CREATE TABLE opportunities (opp_id text, account_id text, contact_id text, type text, product text, stage text,
  amount numeric, created_date date, close_date date);
CREATE TABLE team (user_id text, name text, role text, region text, active boolean, end_date date);
CREATE TABLE territory_changes (account_id text, old_ad text, new_ad text, effective_date date);
CREATE TABLE marketing_ops_changelog (date date, owner text, change text);
CREATE TABLE weekly_report (week_start date, mqls_created int, mqls_worked int, worked_pct numeric);
