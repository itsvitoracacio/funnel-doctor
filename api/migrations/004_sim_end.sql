-- The replay ends at 2026-10-09 00:00 UTC (last tick 2026-10-08 23:59:59). Idempotent.
UPDATE sim_state SET sim_end = '2026-10-09T00:00:00Z' WHERE id = 1 AND sim_end < '2026-10-09T00:00:00Z';
