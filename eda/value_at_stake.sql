/* value_at_stake — an estimated opportunity value for each cause in the Prioritization table (chart 3 causes).
Method: value per MQL by fit tier = opportunity value of healthy leads worked, MQLs created on or after 2026-07-01 (the window where the opportunities table is complete and every tier A-C lead was worked), divided by those MQLs.
Tier D and not-scored leads are valued at $0: ADs do not work them, so no opportunity is expected.
Estimated value of a cause = sum over its MQLs (or never-MQL submissions) of the value per MQL of the lead's fit tier.
It assumes an unworked lead would have converted like a worked healthy lead of the same tier in July-September. Requires healthy_leads.sql and attribution.sql.
Never-MQL submissions: fit tier from the contact's account; contacts without an account are valued at $0 (tier unknown).
*/
SET timezone='UTC';
DROP TABLE IF EXISTS eda.tier_value CASCADE;
CREATE TABLE eda.tier_value AS
SELECT COALESCE(h.fit_tier,'(not scored)') tier, count(*) mqls, count(*) FILTER (WHERE h.worked) worked, count(o.opp_id) opps, COALESCE(sum(o.amount),0) value,
  CASE WHEN count(*) FILTER (WHERE h.worked)>0 THEN COALESCE(sum(o.amount),0)::numeric/count(*) FILTER (WHERE h.worked) ELSE 0 END value_per_worked_mql
FROM eda.healthy h LEFT JOIN eda.healthy_opp o USING (mql_id) WHERE h.mql_date>='2026-07-01' GROUP BY 1;
\echo '== value per worked MQL by fit tier (MQLs from 2026-07-01)'
SELECT tier, mqls, worked, opps, value, round(value_per_worked_mql) value_per_worked_mql FROM eda.tier_value ORDER BY 1;

DROP TABLE IF EXISTS eda.cause_tier CASCADE;
CREATE TABLE eda.cause_tier AS
SELECT a.period,
  CASE a.bucket WHEN 2 THEN 'No real owner' WHEN 3 THEN 'Owner left' WHEN 5 THEN 'Alert not delivered' WHEN 7 THEN 'Customer account' WHEN 8 THEN 'Newsletter after 2026-06-30'
    WHEN 9 THEN 'Work logged, status not updated' WHEN 10 THEN 'Healthy leads, unworked' END cause,
  COALESCE(b.fit_tier,'(not scored)') tier, count(*) n
FROM eda.mql_attr a JOIN eda.mql_base b USING (mql_id) WHERE a.unworked AND a.bucket IN (2,3,5,7,8,9,10) GROUP BY 1,2,3
UNION ALL
SELECT eda.period(date_trunc('week',fs."timestamp")::date),
  CASE WHEN fs.form_id IN ('frm_demo_v2','frm_contact_v2') THEN 'Never an MQL: hand-raisers' ELSE 'Never an MQL: newsletter, buyers guide' END,
  COALESCE(ac.fit_tier,'(not scored)'), count(*)
FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id JOIN contacts c ON c.contact_id=fs.contact_id LEFT JOIN accounts ac ON ac.account_id=c.account_id
WHERE m.mql_id IS NULL GROUP BY 1,2,3;
\echo '== causes by period and fit tier (counts); unworked MQLs and never-MQL submissions, list imports excluded'
SELECT cause, period, tier, n FROM eda.cause_tier ORDER BY cause, period DESC, tier;

\echo '== estimated value by cause and period'
SELECT c.cause, c.period, sum(c.n) leads, round(sum(c.n*COALESCE(v.value_per_worked_mql,0))) est_value,
  round(sum(c.n*COALESCE(v.value_per_worked_mql,0))/sum(c.n)) est_value_per_lead
FROM eda.cause_tier c LEFT JOIN eda.tier_value v USING (tier) GROUP BY 1,2 ORDER BY 1,2 DESC;
\echo '== totals by period'
SELECT c.period, sum(c.n) leads, round(sum(c.n*COALESCE(v.value_per_worked_mql,0))) est_value FROM eda.cause_tier c LEFT JOIN eda.tier_value v USING (tier) GROUP BY 1 ORDER BY 1 DESC;

\echo '== reference: opportunity value actually observed on the unworked MQLs of each cause (created on or after the MQL; opportunities table coverage is partial before July)'
WITH link AS (SELECT o.opp_id, o.amount, m.mql_id, row_number() OVER (PARTITION BY o.opp_id ORDER BY m.mql_timestamp DESC) rn
  FROM opportunities o JOIN mql_events m ON m.contact_id=o.contact_id AND m.mql_timestamp::date<=o.created_date)
SELECT a.period, a.bucket, count(*) opps, sum(l.amount) value FROM link l JOIN eda.mql_attr a USING (mql_id) WHERE l.rn=1 AND a.unworked GROUP BY 1,2 ORDER BY 1 DESC,2;
