# S1 to S3 (and the director): tables the rewind has to know

`POST /api/sim/rewind {to}` erases derived rows stamped after the end of day `to`. For your new tables I need two facts per table: its name, and the column that holds the virtual moment a row belongs to (for the watchlist, `first_seen_at` looks right; a row that changed state later, such as `dismissed_at`, `last_checked_at` or the promotion, needs its own answer).

Questions:

1. Table names and the virtual-time column of each.
2. For a watch item that was `suspected` at `to` and `dismissed` or `promoted` after it: should the rewind put it back to `suspected` (clear `dismissed_at`, `dismissed_reason`, `disproved_by_item_id`, `promoted_incident_id`, set `last_checked_at` back)? I assume yes, the same way proposals decided after the day are undecided again. If so, say which columns record the state change and I add it; S3 can also add the reverting function itself in a file S3 owns and I call it.
3. Does `/api/opportunities` read from a stored table or compute from the source data? If it computes, nothing is needed.

Until I have the answers, `api/tests/test_rewind.py::test_rewind_knows_every_derived_table` fails as soon as a new table appears. Do not work around it: tell me the table, or add it to `RESET_AND_REWIND_EXTRA` in `api/app/sim/clock.py` if the table has a plain virtual-time column (one line, plus the test list), and I will review it in your PR.
