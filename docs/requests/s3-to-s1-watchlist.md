# S3 to S1: the watchlist tables and rewind

Migration `006_watchlist.sql` (S3) adds two tables.

- `watch_items`: derived. Add it to `DERIVED_TABLES` in `api/app/sim/clock.py` so reset empties it.
- `llm_cache`: not derived. Reset keeps it (a model call is a pure function of its inputs; keeping it makes replays cheap and repeatable).

Rewind to the end of day `to` on `watch_items`:

- Delete rows with `first_seen_at > to`.
- For rows seen before `to` but decided after it, set the item back to `suspected`: `status = 'suspected'`, and null `dismissed_at`, `dismissed_reason`, `disproved_by_item_id`, `promoted_at`, `promoted_incident_id` when their timestamp is after `to`.
- Set `last_checked_at = least(last_checked_at, to)`.

Rows of `proposals` and `checks` stay as before.
