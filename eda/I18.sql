/* I18 — Creation (outside X; reported separately).
Hypothesis: qualifying submissions never became MQLs (v2 forms after the 2026-08-04 CMS migration, plus some newsletter and buyers-guide fills).
Refuted if: every submission without an MQL is explained by a rule.
Rule tested for newsletter/buyers-guide: same contact already had an MQL within N days before the submission (N = 30 chosen; 7 and 60 shown).
Reconciles to 1,110 submissions = 1,030 that triggered an MQL + 80 that did not (77 imports have no submission). */
\echo '== reconcile: submissions, triggering an MQL, not; trigger submission used by >1 MQL'
SELECT count(*) subs, count(*) FILTER (WHERE m.mql_id IS NOT NULL) with_mql, count(*) FILTER (WHERE m.mql_id IS NULL) without_mql,
  (SELECT count(*) FROM (SELECT trigger_submission_id FROM mql_events WHERE trigger_submission_id IS NOT NULL GROUP BY 1 HAVING count(*)>1) d) dup_trigger
FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id;
\echo '== submissions without MQL by form and month'
SELECT fs.form_id, to_char(date_trunc('month',fs."timestamp"),'YYYY-MM') AS mth, count(*) n, min("timestamp")::date first_d, max("timestamp")::date last_d
FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
WHERE m.mql_id IS NULL GROUP BY 1,2 ORDER BY 1,2;
\echo '== share of submissions that did not become an MQL, by form, before and after 2026-08-05'
SELECT fs.form_id, fs."timestamp" >= '2026-08-05' after_migration, count(*) subs, count(*) FILTER (WHERE m.mql_id IS NULL) no_mql
FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id GROUP BY 1,2 ORDER BY 1,2;
\echo '== newsletter / buyers-guide non-MQL submissions: earlier MQL of the same contact within N days'
WITH nm AS (
  SELECT fs.* FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
  WHERE m.mql_id IS NULL AND fs.form_id IN ('frm_newsletter','frm_gated_buyers_guide')),
x AS (
  SELECT nm.submission_id, nm.form_id, nm.contact_id, nm."timestamp" ts,
    (SELECT max(e.mql_timestamp) FROM mql_events e WHERE e.contact_id=nm.contact_id AND e.mql_timestamp < nm."timestamp") prev_mql,
    (SELECT min(e.mql_timestamp) FROM mql_events e WHERE e.contact_id=nm.contact_id AND e.mql_timestamp >= nm."timestamp") next_mql
  FROM nm)
SELECT form_id, count(*) n,
  count(*) FILTER (WHERE prev_mql IS NOT NULL) any_prev_mql,
  count(*) FILTER (WHERE ts - prev_mql <= interval '7 days') within_7d,
  count(*) FILTER (WHERE ts - prev_mql <= interval '30 days') within_30d,
  count(*) FILTER (WHERE ts - prev_mql <= interval '60 days') within_60d,
  count(*) FILTER (WHERE prev_mql IS NULL AND next_mql IS NOT NULL) later_mql_only,
  count(*) FILTER (WHERE prev_mql IS NULL AND next_mql IS NULL) no_mql_ever
FROM x GROUP BY 1 ORDER BY 1;
\echo '== the 32 cases (contact, ts, previous MQL and its form, gap days)'
WITH nm AS (
  SELECT fs.* FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
  WHERE m.mql_id IS NULL AND fs.form_id IN ('frm_newsletter','frm_gated_buyers_guide'))
SELECT nm.form_id, nm.contact_id, nm."timestamp"::date sub_d, p.mql_timestamp::date prev_mql_d, p.trigger_form_id prev_form,
  round(extract(epoch FROM nm."timestamp"-p.mql_timestamp)/86400,1) gap_days
FROM nm LEFT JOIN LATERAL (SELECT * FROM mql_events e WHERE e.contact_id=nm.contact_id AND e.mql_timestamp<nm."timestamp" ORDER BY e.mql_timestamp DESC LIMIT 1) p ON true
ORDER BY nm.form_id, nm."timestamp";
\echo '== control: MQL-creating newsletter/buyers-guide submissions with an earlier MQL of the same contact within 30 days (rule would have suppressed them)'
SELECT e.trigger_form_id, count(*) n_with_prior_30d
FROM mql_events e WHERE e.trigger_form_id IN ('frm_newsletter','frm_gated_buyers_guide') AND EXISTS
 (SELECT 1 FROM mql_events p WHERE p.contact_id=e.contact_id AND p.mql_timestamp<e.mql_timestamp AND e.mql_timestamp-p.mql_timestamp<=interval '30 days')
GROUP BY 1;
\echo '== v2 demo/contact submissions (48): lifecycle, MQL ever, activity, opportunities'
WITH v2 AS (SELECT fs.* FROM form_submissions fs WHERE fs.form_id IN ('frm_demo_v2','frm_contact_v2'))
SELECT v2.form_id, count(*) n, count(DISTINCT v2.contact_id) contacts,
  min(v2."timestamp")::date first_d, max(v2."timestamp")::date last_d,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=v2.contact_id)) contact_has_any_mql,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=v2.contact_id AND a."timestamp">=v2."timestamp")) contact_has_activity_after,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=v2.contact_id)) contact_has_opp,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM opportunities o WHERE o.contact_id=v2.contact_id AND o.created_date>=v2."timestamp"::date)) opp_on_or_after
FROM v2 GROUP BY 1 ORDER BY 1;
\echo '== v2 submitters: lifecycle stage of the contact today'
SELECT fs.form_id, c.lifecycle_stage, count(*) FROM form_submissions fs JOIN contacts c USING (contact_id)
WHERE fs.form_id IN ('frm_demo_v2','frm_contact_v2') GROUP BY 1,2 ORDER BY 1,2;
\echo '== v2 submitters: account/customer/country'
SELECT fs.form_id, c.account_id IS NOT NULL has_account, c.country IS NOT NULL has_country, count(*)
FROM form_submissions fs JOIN contacts c USING (contact_id) WHERE fs.form_id IN ('frm_demo_v2','frm_contact_v2') GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== hand-raiser submissions per month: v1+partner MQLs vs v2 non-MQLs'
SELECT to_char(date_trunc('month',fs."timestamp"),'YYYY-MM') AS mth,
  count(*) FILTER (WHERE fs.form_id IN ('frm_demo_v1','frm_demo_v2','frm_contact_v1','frm_contact_v2','frm_partner')) hand_raiser_subs,
  count(*) FILTER (WHERE fs.form_id IN ('frm_demo_v2','frm_contact_v2')) v2_subs,
  count(*) FILTER (WHERE fs.form_id IN ('frm_demo_v1','frm_contact_v1','frm_partner')) v1_partner_subs
FROM form_submissions fs GROUP BY 1 ORDER BY 1;
\echo '== last v1 submission vs first v2 submission (demo, contact)'
SELECT form_id, min("timestamp") first_ts, max("timestamp") last_ts FROM form_submissions WHERE form_id LIKE 'frm_demo%' OR form_id LIKE 'frm_contact%' GROUP BY 1 ORDER BY 1;
\echo '== newsletter/buyers-guide non-MQL submissions: free-mail pattern (inferred rule, not documented). All form submissions by contact email type and MQL outcome'
SELECT fs.form_id IN ('frm_newsletter','frm_gated_buyers_guide') nl_or_guide,
  c.email ~* '@(gmail|yahoo|hotmail|outlook|proton|icloud)\.' free_mail, c.account_id IS NULL no_account,
  count(*) subs, count(*) FILTER (WHERE m.mql_id IS NOT NULL) became_mql
FROM form_submissions fs JOIN contacts c USING (contact_id) LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== the 32: all free-mail, no account, no title, created 2026-07-01+, one source/page each'
SELECT fs.form_id, count(*) n, count(*) FILTER (WHERE c.email ~* '@(gmail|yahoo|hotmail|outlook|proton|icloud)\.') free_mail,
  count(*) FILTER (WHERE c.account_id IS NULL) no_account, count(*) FILTER (WHERE c.title IS NULL) no_title,
  min(c.created_date) min_created, max(c.created_date) max_created
FROM form_submissions fs JOIN contacts c USING (contact_id) LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
WHERE m.mql_id IS NULL AND fs.form_id IN ('frm_newsletter','frm_gated_buyers_guide') GROUP BY 1;
\echo '== any MQL contact with a free-mail address (expect 0 if the pattern is a filter)'
SELECT count(*) mql_with_free_mail FROM mql_events e JOIN contacts c USING (contact_id) WHERE c.email ~* '@(gmail|yahoo|hotmail|outlook|proton|icloud)\.';
\echo '== free-mail, no-account newsletter/guide submissions by contact created_date batch and MQL outcome'
SELECT c.created_date = '2026-07-01' created_0701, count(*) subs, count(*) FILTER (WHERE m.mql_id IS NOT NULL) became_mql, count(*) FILTER (WHERE m.mql_id IS NULL) no_mql
FROM form_submissions fs JOIN contacts c USING (contact_id) LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
WHERE fs.form_id IN ('frm_newsletter','frm_gated_buyers_guide') AND c.account_id IS NULL AND c.email ~* '@(gmail|yahoo|hotmail|outlook|proton|icloud)\.'
GROUP BY 1 ORDER BY 1;
