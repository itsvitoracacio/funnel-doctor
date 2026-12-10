-- M3 follow-ups: (1) repeat contacts and whether any of their MQLs was worked; (2) sensitivity of the dedup gap.
\echo '== per repeat contact: events, worked in-window, ever left MQL (status_today), first/last gap'
WITH r AS (SELECT contact_id FROM mql_events GROUP BY 1 HAVING count(*)>1)
SELECT n_events, count(*) AS contacts,
  count(*) FILTER (WHERE worked_in_window>0) AS contacts_with_event_worked_in_window,
  count(*) FILTER (WHERE left_mql>0) AS contacts_with_event_ever_off_mql
FROM (SELECT e.contact_id, count(*) n_events, count(*) FILTER (WHERE m.w_head) worked_in_window,
             count(*) FILTER (WHERE e.status_today<>'MQL') left_mql
      FROM mql_events e JOIN r USING (contact_id) JOIN eda.m2_flags m USING (mql_id) GROUP BY 1) x
GROUP BY 1 ORDER BY 1;

\echo '== detail of the 17 contacts'
SELECT e.contact_id, e.mql_id, e.mql_timestamp::date AS d, e.trigger_form_id, e.priority, e.status_today, m.w_head AS worked_in_window
FROM mql_events e JOIN eda.m2_flags m USING (mql_id)
WHERE e.contact_id IN (SELECT contact_id FROM mql_events GROUP BY 1 HAVING count(*)>1)
ORDER BY e.contact_id, e.mql_timestamp;

\echo '== dedup sensitivity: keep an MQL only if no earlier MQL of same contact within N days (chain-based)'
SELECT n_days, count(*) FILTER (WHERE kept) AS n_kept, round(100.0*avg(w_head::int) FILTER (WHERE kept),1) AS rate_all,
  round(100.0*avg(w_head::int) FILTER (WHERE kept AND period='baseline'),1) AS rate_baseline,
  round(100.0*avg(w_head::int) FILTER (WHERE kept AND period='post-drop'),1) AS rate_post
FROM generate_series(1,1) g, unnest(ARRAY[0,3,7,14,30,60,365]) n_days,
LATERAL (SELECT m.w_head, m.period, NOT EXISTS (SELECT 1 FROM mql_events p JOIN mql_events e ON e.mql_id=m.mql_id
           WHERE p.contact_id=e.contact_id AND p.mql_timestamp<e.mql_timestamp AND p.mql_timestamp >= e.mql_timestamp - n_days*interval '1 day') AS kept
         FROM eda.m2_flags m) x
GROUP BY n_days ORDER BY n_days;
