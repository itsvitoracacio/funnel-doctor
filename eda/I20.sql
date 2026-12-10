/* I20 — Routing.
Hypothesis: the queue grew from July because more contacts arrive without a country, and some with a country can't be placed.
Refuted if: fewer than half of the queue MQLs from July have no country, OR the monthly count of no-country MQLs is flat from April.
Queue = owner SYS-QUEUE excluding the 22 list-import MQLs that are also queued? (shown both ways). Reconciles to 1,107 / 102 queue MQLs. */
\echo '== monthly: MQLs, queue MQLs (all / non-import), MQLs with no country, no-country by form group'
SELECT to_char(date_trunc('month',mql_timestamp),'YYYY-MM') AS mth, count(*) n,
  count(*) FILTER (WHERE owner_role='System') queue_all,
  count(*) FILTER (WHERE owner_role='System' AND source<>'list_import') queue_nonimport,
  count(*) FILTER (WHERE contact_country IS NULL) no_country_all,
  count(*) FILTER (WHERE contact_country IS NULL AND source<>'list_import') no_country_form,
  count(*) FILTER (WHERE contact_country IS NULL AND form_group='gated') nc_gated,
  count(*) FILTER (WHERE contact_country IS NULL AND form_group='webinar') nc_webinar,
  count(*) FILTER (WHERE contact_country IS NULL AND form_group='newsletter') nc_newsletter,
  count(*) FILTER (WHERE contact_country IS NULL AND form_group='hand-raiser') nc_handraiser
FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== routing reason by month: no-account vs account-holding MQLs'
SELECT to_char(date_trunc('month',mql_timestamp),'YYYY-MM') AS mth, account_id IS NOT NULL has_account, routing_reason, count(*) n
FROM eda.mql_base WHERE source<>'list_import' GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== queue MQLs from July (non-import): flagged no country / no account / both / neither'
SELECT contact_country IS NULL no_country, account_id IS NULL no_account, count(*) n, sum(worked_bus::int) worked
FROM eda.mql_base WHERE owner_role='System' AND source<>'list_import' AND mql_timestamp>='2026-07-01' GROUP BY 1,2 ORDER BY 1,2;
\echo '== queue MQLs Apr-Jun (non-import): same flags'
SELECT contact_country IS NULL no_country, account_id IS NULL no_account, count(*) n
FROM eda.mql_base WHERE owner_role='System' AND source<>'list_import' AND mql_timestamp<'2026-07-01' GROUP BY 1,2 ORDER BY 1,2;
\echo '== last no-account MQL routed by contact_country; first no-account-with-country MQL routed to queue'
SELECT 'last no-account routed by country' what, max(mql_timestamp) ts FROM eda.mql_base WHERE account_id IS NULL AND routing_reason='contact_country'
UNION ALL SELECT 'first no-account with country to queue (non-import)', min(mql_timestamp) FROM eda.mql_base WHERE account_id IS NULL AND contact_country IS NOT NULL AND owner_role='System' AND source<>'list_import'
UNION ALL SELECT 'first no-account with country to queue, after last routed-by-country', min(mql_timestamp) FROM eda.mql_base WHERE account_id IS NULL AND contact_country IS NOT NULL AND owner_role='System' AND source<>'list_import' AND mql_timestamp > (SELECT max(mql_timestamp) FROM eda.mql_base WHERE account_id IS NULL AND routing_reason='contact_country');
\echo '== no-account MQLs with a country, by half-month before/after 2026-07-09: routed by country vs queue (non-import)'
SELECT mql_timestamp::date > '2026-07-09' after_0709, owner_role, count(*) n
FROM eda.mql_base WHERE account_id IS NULL AND contact_country IS NOT NULL AND source<>'list_import' GROUP BY 1,2 ORDER BY 1,2;
\echo '== which countries do the queued-with-country MQLs have vs the routed ones'
SELECT contact_country, owner_role, count(*) n FROM eda.mql_base WHERE account_id IS NULL AND contact_country IS NOT NULL AND source<>'list_import' AND mql_timestamp>='2026-07-01'
GROUP BY 1,2 ORDER BY 3 DESC LIMIT 15;
\echo '== contacts.created_date of no-country contacts that MQL, by month of created_date'
SELECT to_char(date_trunc('month',c.created_date),'YYYY-MM') AS created_mth, count(DISTINCT c.contact_id) contacts, count(*) mqls
FROM eda.mql_base b JOIN contacts c USING (contact_id) WHERE c.country IS NULL GROUP BY 1 ORDER BY 1;
\echo '== contacts without country: all contacts by created month, share with no country'
SELECT to_char(date_trunc('month',created_date),'YYYY-MM') AS created_mth, count(*) contacts, count(*) FILTER (WHERE country IS NULL) no_country
FROM contacts GROUP BY 1 ORDER BY 1;
\echo '== queue and no-country: hand-raiser forms vs the rest from July'
SELECT form_group='hand-raiser' hand_raiser, count(*) n, count(*) FILTER (WHERE contact_country IS NULL) no_country, count(*) FILTER (WHERE owner_role='System') queue
FROM eda.mql_base WHERE mql_timestamp>='2026-07-01' AND source<>'list_import' GROUP BY 1;
\echo '== what queue MQLs from July have in common: form group, product, priority'
SELECT form_group, priority, count(*) n FROM eda.mql_base WHERE owner_role='System' AND source<>'list_import' AND mql_timestamp>='2026-07-01' GROUP BY 1,2 ORDER BY 3 DESC;
\echo '== distinct contacts behind the no-country queue MQLs from July (non-import)'
SELECT count(*) mqls, count(DISTINCT contact_id) contacts FROM eda.mql_base WHERE owner_role='System' AND source<>'list_import' AND mql_timestamp>='2026-07-01' AND contact_country IS NULL;
\echo '== queue share of MQLs with vs without country, from July (non-import)'
SELECT contact_country IS NULL no_country, count(*) n, count(*) FILTER (WHERE owner_role='System') queue, round(100.0*avg((owner_role='System')::int),1) queue_pct
FROM eda.mql_base WHERE mql_timestamp>='2026-07-01' AND source<>'list_import' GROUP BY 1 ORDER BY 1;
\echo '== non-import no-country MQL contacts: contact created month vs MQL month (premise check: do more no-country contacts arrive, or do older ones start to MQL?)'
SELECT to_char(date_trunc('month',c.created_date),'YYYY-MM') AS contact_created, to_char(date_trunc('month',b.mql_timestamp),'YYYY-MM') AS mql_month, count(*) mqls, count(DISTINCT b.contact_id) contacts
FROM eda.mql_base b JOIN contacts c USING (contact_id) WHERE b.contact_country IS NULL AND b.source<>'list_import' GROUP BY 1,2 ORDER BY 1,2;
\echo '== all contacts created without country, by created month (excluding the 77 import contacts), with and without MQL'
SELECT to_char(date_trunc('month',c.created_date),'YYYY-MM') AS contact_created, count(*) no_country_contacts,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='form')) mql_via_form
FROM contacts c WHERE c.country IS NULL AND NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='list_import') GROUP BY 1 ORDER BY 1;
\echo '== SIDE QUERY (exploratory): what the no-country non-import MQL contacts have in common, by contact created month group and MQL period'
SELECT CASE WHEN c.created_date < '2026-06-01' THEN 'created Mar-May' ELSE 'created Jul-Sep' END created_grp,
  CASE WHEN b.mql_timestamp < '2026-07-01' THEN 'MQL Apr-Jun' ELSE 'MQL Jul-Sep' END mql_grp,
  count(*) n, count(*) FILTER (WHERE b.account_id IS NULL) no_account,
  count(*) FILTER (WHERE c.email ~* '@(gmail|yahoo|hotmail|outlook|proton|icloud)\.') free_mail,
  count(*) FILTER (WHERE c.title IS NULL) no_title,
  count(*) FILTER (WHERE b.form_group='gated') gated, count(*) FILTER (WHERE b.form_group='webinar') webinar, count(*) FILTER (WHERE b.form_group='newsletter') newsletter, count(*) FILTER (WHERE b.form_group='hand-raiser') hand_raiser,
  count(*) FILTER (WHERE fs.source='email') src_email, count(*) FILTER (WHERE fs.source='organic_search') src_organic, count(*) FILTER (WHERE fs.source='direct') src_direct, count(*) FILTER (WHERE fs.source NOT IN ('email','organic_search','direct')) src_other,
  count(*) FILTER (WHERE fs.campaign_id IS NOT NULL) with_campaign
FROM eda.mql_base b JOIN contacts c USING (contact_id) LEFT JOIN form_submissions fs ON fs.submission_id=b.trigger_submission_id
WHERE b.contact_country IS NULL AND b.source<>'list_import' GROUP BY 1,2 ORDER BY 1,2;
\echo '== same: contact attributes vs MQL-month: first form submission date of the Mar-created no-country contacts (do they submit earlier without MQL?)'
SELECT count(*) contacts, count(*) FILTER (WHERE first_sub < '2026-07-01') first_sub_before_jul, min(first_sub)::date, max(first_sub)::date,
  count(*) FILTER (WHERE n_subs>1) multi_sub
FROM (SELECT c.contact_id, min(fs."timestamp") first_sub, count(*) n_subs FROM contacts c JOIN form_submissions fs USING (contact_id)
      WHERE c.country IS NULL AND c.created_date < '2026-06-01' AND NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='list_import') GROUP BY 1) x;
\echo '== Mar-created no-country contacts (non-import): submissions per contact over time, and MQL outcome per submission month'
SELECT to_char(date_trunc('month',fs."timestamp"),'YYYY-MM') AS sub_mth, count(*) subs, count(*) FILTER (WHERE m.mql_id IS NOT NULL) became_mql
FROM contacts c JOIN form_submissions fs USING (contact_id) LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
WHERE c.country IS NULL AND c.created_date < '2026-06-01' AND NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='list_import') GROUP BY 1 ORDER BY 1;
\echo '== all contacts (any country) by created month: share that ever MQLs, and share of MQL contacts whose first MQL is in Jul-Sep'
SELECT c.country IS NULL no_country, c.created_date < '2026-06-01' created_before_jun,
  count(*) contacts, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='form')) form_mql_ever,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='form' AND e.mql_timestamp>='2026-07-01')) mql_jul_sep
FROM contacts c WHERE NOT EXISTS (SELECT 1 FROM mql_events e WHERE e.contact_id=c.contact_id AND e.source='list_import') GROUP BY 1,2 ORDER BY 1,2;
\echo '== contact country present: contacts created Mar-May and MQL month (same pattern for contacts with a country?)'
SELECT to_char(date_trunc('month',b.mql_timestamp),'YYYY-MM') AS mql_mth, count(*) FILTER (WHERE c.created_date<'2026-06-01') from_mar_may_contacts, count(*) FILTER (WHERE c.created_date>='2026-06-01') from_jun_plus_contacts
FROM eda.mql_base b JOIN contacts c USING (contact_id) WHERE b.contact_country IS NOT NULL AND b.source<>'list_import' GROUP BY 1 ORDER BY 1;
\echo '== SIDE QUERY 2: accounts with no ad_owner: count, region, and their MQLs by month (account-holding queue MQLs)'
SELECT count(*) accounts, count(*) FILTER (WHERE region IS NULL) no_region, count(*) FILTER (WHERE ad_owner IS NULL) no_ad,
  count(*) FILTER (WHERE ad_owner IS NULL AND region IS NULL) no_ad_no_region FROM accounts;
SELECT to_char(date_trunc('month',b.mql_timestamp),'YYYY-MM') AS mql_mth,
  count(*) FILTER (WHERE a.ad_owner IS NULL) mqls_on_no_ad_accounts, count(*) FILTER (WHERE a.ad_owner IS NULL AND b.contact_country IS NULL) of_which_no_country,
  count(*) FILTER (WHERE a.ad_owner IS NOT NULL AND b.contact_country IS NULL) acct_with_ad_no_country,
  count(*) FILTER (WHERE a.ad_owner IS NOT NULL AND b.owner_role='System') acct_with_ad_but_queue
FROM eda.mql_base b JOIN accounts a USING (account_id) GROUP BY 1 ORDER BY 1;
\echo '== no-AD accounts: do they have region, segment, tier, and when were their contacts created / first MQL'
SELECT a.region, a.fit_tier, a.customer_status, count(DISTINCT a.account_id) accounts, count(DISTINCT c.contact_id) contacts, count(b.mql_id) mqls
FROM accounts a LEFT JOIN contacts c USING (account_id) LEFT JOIN eda.mql_base b ON b.contact_id=c.contact_id WHERE a.ad_owner IS NULL GROUP BY 1,2,3 ORDER BY 6 DESC LIMIT 12;
\echo '== MQLs on accounts WITH an AD but contact has no country: routed how (is country what drives the queue, or the account AD?)'
SELECT b.contact_country IS NULL no_country, b.owner_role, b.routing_reason, count(*) n FROM eda.mql_base b JOIN accounts a USING (account_id) WHERE a.ad_owner IS NOT NULL GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '== the 25 Mar-May no-country contacts that MQL in Jul-Sep: their accounts (ad_owner, region) and when the account got contacts / earlier MQLs on the same account'
SELECT a.ad_owner IS NULL account_has_no_ad, a.region IS NULL account_no_region, count(*) mqls, count(DISTINCT a.account_id) accounts,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM eda.mql_base p WHERE p.account_id=b.account_id AND p.mql_timestamp<b.mql_timestamp)) account_had_earlier_mql
FROM eda.mql_base b JOIN contacts c USING (contact_id) JOIN accounts a ON a.account_id=b.account_id
WHERE b.contact_country IS NULL AND b.source<>'list_import' AND c.created_date<'2026-06-01' AND b.mql_timestamp>='2026-07-01' GROUP BY 1,2;
\echo '== contact created_date distribution of those 25 (is created_date a single batch date?)'
SELECT c.created_date, count(*) FROM eda.mql_base b JOIN contacts c USING (contact_id) WHERE b.contact_country IS NULL AND b.source<>'list_import' GROUP BY 1 ORDER BY 1;
