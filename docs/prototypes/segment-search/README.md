# Segment search prototype

Scratch code that proved the method in SPEC section 12, step 3. It is a reference for S3, not a library: rewrite it inside `api/app/learning/`.

- `big_table.sql`: the table, one row per input, cut off at `as_of` (edit the timestamp in `params`). On the full data it gives 1,187 rows: 347 worked, 808 unworked, 32 excluded.
- `m3.py`: loads the table at a tick, builds the plain-code `step_failed` and `has_account` columns, and holds the read-only helpers.
- `prop.py`: the plain-code scan and the date rule (earliest date from which a segment is 100% unworked, `MINN` inputs or more).
- `prop2.py`: the proposer, refine and rater calls, the 85% overlap drop, and the weekly replay.
- `score_p.py`: scores a replay against an answer key. The key comes from the oracle data, never from the models.

Results of the last replays (24 weekly runs, about 4 cents each, `gpt-4.1-mini`): with `MINN` 5 the newsletter pattern (true start 2026-06-30) was caught on 2026-07-13 and the tier D pattern (true start 2026-07-01) on 2026-07-27 or 2026-08-10, with a date error of 0 days. With `MINN` 10 the newsletter was caught on 2026-07-20 or 07-27 and tier D between 2026-09-07 and 2026-10-05. Customers never worked was caught between 2026-05-18 and 2026-05-25 at either limit. At `MINN` 5 about 10 kept segments matched nothing known, at 10 about 3. Results vary from run to run by weeks, so judge on several replays.
