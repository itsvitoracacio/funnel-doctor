/* M2 — "worked" counts moves by anyone (AE, tool) and any status (incl. Disqualified), which may not mean sales work.
Hypothesis: the headline worked rate is inflated by non-AD changes and Disqualified.
Refuted if: the rate under (a) AD-made changes and (b) AD-made excluding Disqualified is within 2 points of the headline in BOTH periods.
Headline = V2 (business window). Rate = pooled worked / created over the period's MQLs. Reconciles to 1,107 MQLs (347 worked).
(a) = any in-window change by an AD; (b) = any in-window AD change to a status other than MQL/Disqualified.
*/
CREATE OR REPLACE VIEW eda.m2_flags AS
SELECT f.mql_id, f.wk, eda.period(f.wk) AS period, f.priority, f.mql_timestamp, f.end_bus,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_at<=f.end_bus) AS w_head,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status<>'MQL' AND h.changed_by='ad' AND h.changed_at<=f.end_bus) AS w_a,
  EXISTS (SELECT 1 FROM mql_status_history h WHERE h.mql_id=f.mql_id AND h.new_status NOT IN ('MQL','Disqualified') AND h.changed_by='ad' AND h.changed_at<=f.end_bus) AS w_b
FROM eda.m1_flags f;

\echo '== 1. worked in-window (headline): first change by changed_by x new_status (total 347)'
SELECT c.changed_by, c.new_status, count(*) AS n, round(100.0*count(*)/sum(count(*)) OVER (),1) AS pct_of_worked
FROM eda.m2_flags m JOIN eda.first_change c USING (mql_id)
WHERE m.w_head GROUP BY 1,2 ORDER BY 1,2;

\echo '== 1b. same, by period (first change)'
SELECT m.period, c.changed_by, c.new_status, count(*) AS n
FROM eda.m2_flags m JOIN eda.first_change c USING (mql_id)
WHERE m.w_head GROUP BY 1,2,3 ORDER BY 1,2,3;

\echo '== 2. worked rate: headline vs (a) AD-made vs (b) AD-made excl Disqualified'
SELECT period, count(*) AS n,
  count(*) FILTER (WHERE w_head) AS worked_head, round(100.0*count(*) FILTER (WHERE w_head)/count(*),1) AS rate_head,
  count(*) FILTER (WHERE w_a)    AS worked_a,    round(100.0*count(*) FILTER (WHERE w_a)/count(*),1)    AS rate_a,
  count(*) FILTER (WHERE w_b)    AS worked_b,    round(100.0*count(*) FILTER (WHERE w_b)/count(*),1)    AS rate_b,
  round(100.0*count(*) FILTER (WHERE w_a)/count(*) - 100.0*count(*) FILTER (WHERE w_head)/count(*),1) AS gap_a_pts,
  round(100.0*count(*) FILTER (WHERE w_b)/count(*) - 100.0*count(*) FILTER (WHERE w_head)/count(*),1) AS gap_b_pts
FROM eda.m2_flags GROUP BY ROLLUP(period) ORDER BY period NULLS LAST;

\echo '== 2b. drop (pre-drop to post-drop, points) under each definition'
WITH r AS (SELECT period, 100.0*avg(w_head::int) h, 100.0*avg(w_a::int) a, 100.0*avg(w_b::int) b FROM eda.m2_flags GROUP BY 1)
SELECT round((SELECT h FROM r WHERE period='post-drop')-(SELECT h FROM r WHERE period='pre-drop'),1) AS drop_head,
       round((SELECT a FROM r WHERE period='post-drop')-(SELECT a FROM r WHERE period='pre-drop'),1) AS drop_a,
       round((SELECT b FROM r WHERE period='post-drop')-(SELECT b FROM r WHERE period='pre-drop'),1) AS drop_b;

\echo '== 3. ad_activity rows in [mql_timestamp, window end] for the MQL contact, by user role (all MQLs; MQLs with >=1 row)'
WITH a AS (
  SELECT m.mql_id, m.w_head, t.role, count(*) AS rows
  FROM eda.m2_flags m JOIN mql_events e USING (mql_id)
  JOIN ad_activity x ON x.contact_id=e.contact_id AND x."timestamp" BETWEEN m.mql_timestamp AND m.end_bus
  JOIN team t ON t.user_id=x.user_id GROUP BY 1,2,3)
SELECT role, w_head AS worked, count(DISTINCT mql_id) AS mqls_with_activity, sum(rows) AS activity_rows FROM a GROUP BY 1,2 ORDER BY 1,2;

\echo '== 3b. in-window ad_activity rows total vs all 379 rows; and MQLs with any in-window activity by worked'
SELECT (SELECT count(*) FROM ad_activity) AS all_rows,
  (SELECT count(*) FROM ad_activity x JOIN mql_events e USING (contact_id) JOIN eda.m2_flags m USING (mql_id) WHERE x."timestamp" BETWEEN m.mql_timestamp AND m.end_bus) AS rows_in_any_window;
SELECT w_head AS worked, count(*) AS mqls,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM ad_activity x JOIN mql_events e ON e.contact_id=x.contact_id WHERE e.mql_id=m.mql_id AND x."timestamp" BETWEEN m.mql_timestamp AND m.end_bus)) AS with_activity
FROM eda.m2_flags m GROUP BY 1 ORDER BY 1;
