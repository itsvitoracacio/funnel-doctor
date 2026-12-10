-- Exploratory (not a plan hypothesis): changed_by vs changed_by_user, history vs ad_activity, owner roles, AE-first MQLs.
\echo '== 1. changed_by x role of changed_by_user x whether user = owner_at_mql / same region as owner'
SELECT h.changed_by, t.role AS user_role, (h.changed_by_user IS NULL) AS user_null, count(*) AS rows,
  count(*) FILTER (WHERE h.changed_by_user = e.owner_at_mql) AS user_is_owner,
  count(*) FILTER (WHERE t.region = ot.region) AS same_region_as_owner
FROM mql_status_history h JOIN mql_events e USING (mql_id) LEFT JOIN team t ON t.user_id=h.changed_by_user LEFT JOIN team ot ON ot.user_id=e.owner_at_mql
GROUP BY 1,2,3 ORDER BY 1,2,3;

\echo '== 2. history rows (non-initial) with an ad_activity row for the same contact: exact timestamp, same user, same minute, same day'
SELECT h.changed_by, count(*) AS rows,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND a."timestamp"=h.changed_at)) AS exact_ts,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND a."timestamp"=h.changed_at AND a.user_id=h.changed_by_user)) AS exact_ts_same_user,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND abs(extract(epoch FROM a."timestamp"-h.changed_at))<=60)) AS within_1min,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND a."timestamp"::date=h.changed_at::date)) AS same_day,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND a."timestamp" BETWEEN e.mql_timestamp AND h.changed_at)) AS any_activity_before_change
FROM mql_status_history h JOIN mql_events e USING (mql_id) WHERE h.old_status IS NOT NULL GROUP BY 1 ORDER BY 1;

\echo '== 3. owner_at_mql by team role / active'
SELECT t.role, t.active, count(*) AS mqls FROM mql_events e JOIN team t ON t.user_id=e.owner_at_mql GROUP BY 1,2 ORDER BY 1,2;

\echo '== 4. the 77 AE-first in-window MQLs: AD activity in window (contact), AE activity in window, activity types'
CREATE TEMP TABLE ae77 AS
SELECT m.mql_id, e.contact_id, c.changed_at, c.changed_by_user, c.new_status, m.mql_timestamp, m.end_bus
FROM eda.m2_flags m JOIN eda.first_change c USING (mql_id) JOIN mql_events e USING (mql_id) WHERE m.w_head AND c.changed_by='ae';
SELECT count(*) AS n,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a JOIN team t ON t.user_id=a.user_id WHERE a.contact_id=s.contact_id AND t.role='AD' AND a."timestamp" BETWEEN s.mql_timestamp AND s.end_bus)) AS with_ad_activity_in_window,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a JOIN team t ON t.user_id=a.user_id WHERE a.contact_id=s.contact_id AND t.role='AE' AND a."timestamp" BETWEEN s.mql_timestamp AND s.end_bus)) AS with_ae_activity_in_window,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=s.contact_id AND a."timestamp" BETWEEN s.mql_timestamp AND s.end_bus)) AS with_any_activity_in_window,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=s.contact_id AND a."timestamp"=s.changed_at)) AS activity_at_exact_change_ts
FROM ae77 s;
\echo '-- activity rows in window for these 77 contacts, by user role and type'
SELECT t.role, a.type, count(*) AS rows, count(DISTINCT s.mql_id) AS mqls
FROM ae77 s JOIN ad_activity a ON a.contact_id=s.contact_id AND a."timestamp" BETWEEN s.mql_timestamp AND s.end_bus JOIN team t ON t.user_id=a.user_id GROUP BY 1,2 ORDER BY 1,2;
\echo '-- the AE who changed status: owner of the account? same region as AD owner? new_status'
SELECT t.role AS changer_role, (t.region=ot.region) AS same_region_as_ad_owner, s.new_status, count(*) AS n
FROM ae77 s JOIN mql_events e USING (mql_id) LEFT JOIN team t ON t.user_id=s.changed_by_user LEFT JOIN team ot ON ot.user_id=e.owner_at_mql GROUP BY 1,2,3 ORDER BY 1,2,3;
\echo '-- same, for comparison: AD-first in-window MQLs with AD activity in window'
SELECT count(*) AS ad_first, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity a WHERE a.contact_id=e.contact_id AND a."timestamp" BETWEEN m.mql_timestamp AND m.end_bus)) AS with_any_activity
FROM eda.m2_flags m JOIN eda.first_change c USING (mql_id) JOIN mql_events e USING (mql_id) WHERE m.w_head AND c.changed_by='ad';
