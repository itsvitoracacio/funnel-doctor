-- Helpers shared by the EDA queries. Everything lives in schema eda. UTC throughout.
CREATE SCHEMA IF NOT EXISTS eda;
SET timezone = 'UTC';

-- n weekdays (Mon-Fri) after the date of ts, same time of day. A Saturday/Sunday start counts
-- as Monday 00:00. This equals "120 business hours": weekend time does not count.
CREATE OR REPLACE FUNCTION eda.add_bdays(ts timestamptz, n int) RETURNS timestamptz
LANGUAGE sql IMMUTABLE AS $$
  WITH s AS (
    SELECT CASE extract(isodow FROM ts)
             WHEN 6 THEN date_trunc('day', ts) + interval '2 days'
             WHEN 7 THEN date_trunc('day', ts) + interval '1 day'
             ELSE ts END AS t0
  ), d AS (
    SELECT t0, (SELECT g::date FROM generate_series(t0::date + 1, t0::date + 2*n + 3, interval '1 day') g
                WHERE extract(isodow FROM g) < 6 ORDER BY g OFFSET n - 1 LIMIT 1) AS d1
    FROM s
  )
  SELECT d1 + (t0 - date_trunc('day', t0)) FROM d
$$;

-- First status change off 'MQL' per MQL (earliest changed_at; ties broken by history_id).
CREATE OR REPLACE VIEW eda.first_change AS
SELECT DISTINCT ON (mql_id) mql_id, changed_at, new_status, changed_by, changed_by_user
FROM mql_status_history WHERE new_status <> 'MQL'
ORDER BY mql_id, changed_at, history_id;

-- Period label by MQL week (Monday start): pre-drop = weeks to 2026-08-10, post-drop = weeks from 2026-08-17.
CREATE OR REPLACE FUNCTION eda.period(wk date) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN wk <= '2026-08-10' THEN 'pre-drop' ELSE 'post-drop' END
$$;
