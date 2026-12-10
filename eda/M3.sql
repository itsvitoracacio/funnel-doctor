/* M3 — duplicate MQL events per person inflate the denominator.
Hypothesis: contacts with more than one mql_events row inflate the denominator and depress the rate.
Refuted if: the deduplicated worked rate (one MQL per contact per 30 days, the first) is within 1 point of the headline.
Headline = V2. Reconciles to 1,107 MQLs. Dedup rule: anchor-based. The first MQL of a contact opens a 30-day block
(mql_timestamp + 30 days); later MQLs inside the block are dropped; the next MQL after the block opens a new one.
Alternative (any earlier MQL within the prior 30 days, chain-based) is reported too.
*/
\echo '== 1. contacts by number of MQLs'
SELECT n_mqls, count(*) AS contacts, sum(n_mqls) AS mqls FROM (SELECT contact_id, count(*) n_mqls FROM mql_events GROUP BY 1) x GROUP BY 1 ORDER BY 1;

\echo '== 2. gap in days between consecutive MQLs of the same contact (distribution) and status of the earlier MQL'
WITH s AS (
  SELECT e.*, lead(mql_timestamp) OVER w AS next_ts, lead(mql_id) OVER w AS next_id,
         extract(epoch FROM lead(mql_timestamp) OVER w - mql_timestamp)/86400 AS gap_days
  FROM mql_events e WINDOW w AS (PARTITION BY contact_id ORDER BY mql_timestamp, mql_id))
SELECT count(*) AS consecutive_pairs, round(min(gap_days)::numeric,1) AS min_gap, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY gap_days)::numeric,1) AS median_gap,
       round(max(gap_days)::numeric,1) AS max_gap, count(*) FILTER (WHERE gap_days<=30) AS within_30d, count(*) FILTER (WHERE gap_days<=7) AS within_7d,
       count(*) FILTER (WHERE gap_days<=5) AS within_5d
FROM s WHERE next_ts IS NOT NULL;

WITH s AS (
  SELECT e.mql_id, e.status_today, e.priority, e.source, m.w_head,
         extract(epoch FROM lead(e.mql_timestamp) OVER w - e.mql_timestamp)/86400 AS gap_days
  FROM mql_events e JOIN eda.m2_flags m USING (mql_id) WINDOW w AS (PARTITION BY e.contact_id ORDER BY e.mql_timestamp, e.mql_id))
SELECT 'earlier MQLs (have a later MQL)' AS grp, count(*) n, count(*) FILTER (WHERE w_head) AS worked,
       count(*) FILTER (WHERE status_today='MQL') AS still_mql, count(*) FILTER (WHERE source='list_import') AS imports
FROM s WHERE gap_days IS NOT NULL;

\echo '== 3. dedup (anchor-based, 30 days) vs headline'
CREATE TEMP TABLE kept AS
WITH RECURSIVE o AS (
  SELECT mql_id, contact_id, mql_timestamp, row_number() OVER (PARTITION BY contact_id ORDER BY mql_timestamp, mql_id) rn FROM mql_events),
r AS (
  SELECT mql_id, contact_id, mql_timestamp, rn, mql_timestamp AS anchor_ts FROM o WHERE rn=1
  UNION ALL
  SELECT o.mql_id, o.contact_id, o.mql_timestamp, o.rn,
         CASE WHEN o.mql_timestamp < r.anchor_ts + interval '30 days' THEN r.anchor_ts ELSE o.mql_timestamp END
  FROM r JOIN o ON o.contact_id=r.contact_id AND o.rn=r.rn+1)
SELECT mql_id, (mql_timestamp = anchor_ts) AS kept FROM r;
SELECT count(*) FILTER (WHERE kept) AS kept, count(*) FILTER (WHERE NOT kept) AS dropped, count(*) AS total FROM kept;

SELECT m.period, count(*) AS n_all, round(100.0*avg(m.w_head::int),1) AS rate_head,
       count(*) FILTER (WHERE k.kept) AS n_dedup, round(100.0*avg(m.w_head::int) FILTER (WHERE k.kept),1) AS rate_dedup,
       round(100.0*avg(m.w_head::int) FILTER (WHERE k.kept) - 100.0*avg(m.w_head::int),1) AS gap_pts
FROM eda.m2_flags m JOIN kept k USING (mql_id) GROUP BY ROLLUP(m.period) ORDER BY m.period NULLS LAST;

\echo '== 3b. alternative: drop any MQL with an earlier MQL of the same contact in the prior 30 days (chain-based)'
WITH c AS (
  SELECT e.mql_id, NOT EXISTS (SELECT 1 FROM mql_events p WHERE p.contact_id=e.contact_id AND p.mql_timestamp<e.mql_timestamp
         AND p.mql_timestamp >= e.mql_timestamp - interval '30 days') AS kept FROM mql_events e)
SELECT m.period, count(*) FILTER (WHERE c.kept) AS n_dedup, round(100.0*avg(m.w_head::int) FILTER (WHERE c.kept),1) AS rate_dedup,
       round(100.0*avg(m.w_head::int) FILTER (WHERE c.kept) - 100.0*avg(m.w_head::int),1) AS gap_pts
FROM eda.m2_flags m JOIN c USING (mql_id) GROUP BY ROLLUP(m.period) ORDER BY m.period NULLS LAST;

\echo '== 4. dropped MQLs: how they fared'
SELECT count(*) AS dropped, count(*) FILTER (WHERE w_head) AS worked, round(100.0*avg(w_head::int),1) AS rate
FROM eda.m2_flags m JOIN kept k USING (mql_id) WHERE NOT k.kept;
