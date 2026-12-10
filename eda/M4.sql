/* M4 — derived table mql_events disagrees with its source tables or rules.
Hypothesis: mql_events doesn't agree with its source tables or stated rules.
Refuted if: every check returns 0 violations.
Output: violations per check. Reconciles to 1,107 MQLs.
*/
WITH hist AS (
  SELECT h.*, lag(new_status) OVER w AS prev_new, row_number() OVER w AS rn
  FROM mql_status_history h WINDOW w AS (PARTITION BY mql_id ORDER BY changed_at, history_id)
), chk AS (
  SELECT 'a1 status_today = last new_status' AS chk,
    (SELECT count(*) FROM mql_events e JOIN LATERAL (SELECT new_status FROM mql_status_history h WHERE h.mql_id=e.mql_id ORDER BY changed_at DESC, history_id DESC LIMIT 1) l ON true WHERE l.new_status IS DISTINCT FROM e.status_today)
    + (SELECT count(*) FROM mql_events e WHERE NOT EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=e.mql_id)) AS violations
  UNION ALL SELECT 'b1 owner_at_mql = routing_log.assigned_to',
    (SELECT count(*) FROM mql_events e LEFT JOIN routing_log r USING (mql_id) WHERE r.assigned_to IS DISTINCT FROM e.owner_at_mql)
  UNION ALL SELECT 'b2 current_owner = owner_at_mql', (SELECT count(*) FROM mql_events WHERE current_owner IS DISTINCT FROM owner_at_mql)
  UNION ALL SELECT 'b3 exactly one routing_log row per MQL',
    (SELECT count(*) FROM mql_events e WHERE (SELECT count(*) FROM routing_log r WHERE r.mql_id=e.mql_id) <> 1)
  UNION ALL SELECT 'c1 first history row: old NULL, new MQL',
    (SELECT count(*) FROM hist WHERE rn=1 AND (old_status IS NOT NULL OR new_status<>'MQL'))
  UNION ALL SELECT 'c2 old_status = previous new_status (rows after the first)',
    (SELECT count(*) FROM hist WHERE rn>1 AND old_status IS DISTINCT FROM prev_new)
  UNION ALL SELECT 'c3 exactly one initial row (old_status NULL) per MQL',
    (SELECT count(*) FROM mql_events e WHERE (SELECT count(*) FROM mql_status_history h WHERE h.mql_id=e.mql_id AND h.old_status IS NULL) <> 1)
  UNION ALL SELECT 'c4 initial row timestamp = mql_timestamp',
    (SELECT count(*) FROM mql_events e JOIN mql_status_history h ON h.mql_id=e.mql_id AND h.old_status IS NULL WHERE h.changed_at <> e.mql_timestamp)
  UNION ALL SELECT 'd1 mql_timestamp = trigger submission timestamp (form MQLs)',
    (SELECT count(*) FROM mql_events e JOIN form_submissions s ON s.submission_id=e.trigger_submission_id WHERE s."timestamp" <> e.mql_timestamp)
  UNION ALL SELECT 'd2 contact_id = submission contact_id',
    (SELECT count(*) FROM mql_events e JOIN form_submissions s ON s.submission_id=e.trigger_submission_id WHERE s.contact_id <> e.contact_id)
  UNION ALL SELECT 'd3 trigger_form_id = submission form_id',
    (SELECT count(*) FROM mql_events e JOIN form_submissions s ON s.submission_id=e.trigger_submission_id WHERE s.form_id <> e.trigger_form_id)
  UNION ALL SELECT 'd4 trigger_form_id set but submission missing',
    (SELECT count(*) FROM mql_events e WHERE e.trigger_submission_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM form_submissions s WHERE s.submission_id=e.trigger_submission_id))
  UNION ALL SELECT 'e priority = rule (demo/partner P1, else P2, imports P2)',
    (SELECT count(*) FROM mql_events e WHERE e.priority IS DISTINCT FROM
      CASE WHEN e.source='list_import' THEN 'P2' WHEN e.trigger_form_id LIKE 'frm_demo%' OR e.trigger_form_id LIKE 'frm_partner%' THEN 'P1' ELSE 'P2' END)
  UNION ALL SELECT 'f source=list_import iff trigger_form_id IS NULL',
    (SELECT count(*) FROM mql_events WHERE (source='list_import') <> (trigger_form_id IS NULL))
  UNION ALL SELECT 'f2 trigger_submission_id NULL iff trigger_form_id NULL',
    (SELECT count(*) FROM mql_events WHERE (trigger_submission_id IS NULL) <> (trigger_form_id IS NULL))
  UNION ALL SELECT 'g1 status_history.changed_at < mql_timestamp',
    (SELECT count(*) FROM mql_status_history h JOIN mql_events e USING (mql_id) WHERE h.changed_at < e.mql_timestamp)
  UNION ALL SELECT 'g2 routing_log.assigned_at < mql_timestamp',
    (SELECT count(*) FROM routing_log r JOIN mql_events e USING (mql_id) WHERE r.assigned_at < e.mql_timestamp)
  UNION ALL SELECT 'g3 notifications_log.sent_at < mql_timestamp',
    (SELECT count(*) FROM notifications_log n JOIN mql_events e USING (mql_id) WHERE n.sent_at < e.mql_timestamp)
)
SELECT chk, violations, (SELECT count(*) FROM mql_events) AS mqls FROM chk ORDER BY chk;

\echo '== sizes of the g-check distributions (equal timestamps allowed; strictly earlier = violation)'
SELECT 'history same-instant as mql_timestamp (non-initial rows)' AS what, count(*) FROM mql_status_history h JOIN mql_events e USING (mql_id) WHERE h.old_status IS NOT NULL AND h.changed_at = e.mql_timestamp
UNION ALL SELECT 'assigned_at = mql_timestamp', count(*) FROM routing_log r JOIN mql_events e USING (mql_id) WHERE r.assigned_at = e.mql_timestamp
UNION ALL SELECT 'sent_at = mql_timestamp', count(*) FROM notifications_log n JOIN mql_events e USING (mql_id) WHERE n.sent_at = e.mql_timestamp;
