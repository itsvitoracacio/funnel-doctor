/* S1 — How is the worked rate distributed?
Question: worked rate (business = headline, calendar = alt), n and worked, pre-drop vs post-drop and change, by 11 cuts.
Output: one block per cut; each cut's rows sum to pre-drop 875 and post-drop 232 MQLs.
Reconcile check at the end. Low-n flag: n < 20 in either period.
*/
CREATE OR REPLACE VIEW eda.s1_cuts AS
SELECT b.*, x.cut, x.val FROM eda.mql_base b, LATERAL (VALUES
  ('01 priority', b.priority),
  ('02 owner region', coalesce(b.owner_region,'(none)')),
  ('03 contact country', coalesce(b.contact_country,'(none)')),
  ('04 trigger form', coalesce(b.trigger_form_id,'(list import)')),
  ('05 source', b.source),
  ('06 campaign', coalesce(b.campaign_id,'(none)')),
  ('07 product_interest', coalesce(b.product_interest,'(n/a: import or webinar)')),
  ('08 account fit_tier', CASE WHEN b.account_id IS NULL THEN '(no account)' ELSE coalesce(nullif(b.fit_tier,''),'(unscored)') END),
  ('09 account customer_status', coalesce(b.customer_status,'(no account)')),
  ('10 owner AD', b.owner_at_mql),
  ('11 owner active flag', CASE WHEN b.owner_role='System' THEN 'system queue' WHEN b.owner_active THEN 'active AD' ELSE 'inactive AD' END)
) x(cut, val);

\echo '== S1 all cuts (rate in %, chg = post - base in pts; cal = calendar-window rate)'
SELECT cut, val,
  count(*) FILTER (WHERE period='pre-drop') n_b, sum(worked_bus::int) FILTER (WHERE period='pre-drop') w_b,
  round(100.0*avg(worked_bus::int) FILTER (WHERE period='pre-drop'),1) r_b,
  count(*) FILTER (WHERE period='post-drop') n_p, sum(worked_bus::int) FILTER (WHERE period='post-drop') w_p,
  round(100.0*avg(worked_bus::int) FILTER (WHERE period='post-drop'),1) r_p,
  round(100.0*(avg(worked_bus::int) FILTER (WHERE period='post-drop') - avg(worked_bus::int) FILTER (WHERE period='pre-drop')),1) chg,
  round(100.0*avg(worked_cal::int) FILTER (WHERE period='pre-drop'),1) rcal_b,
  round(100.0*avg(worked_cal::int) FILTER (WHERE period='post-drop'),1) rcal_p,
  CASE WHEN count(*) FILTER (WHERE period='pre-drop')<20 OR count(*) FILTER (WHERE period='post-drop')<20 THEN 'low-n' END flag
FROM eda.s1_cuts 
GROUP BY cut, val ORDER BY cut, val;

\echo '== S1 reconcile: per cut, pre-drop n (875) and post-drop n (232)'
SELECT cut, count(*) FILTER (WHERE period='pre-drop') n_b, count(*) FILTER (WHERE period='post-drop') n_p
FROM eda.s1_cuts GROUP BY cut ORDER BY cut;
