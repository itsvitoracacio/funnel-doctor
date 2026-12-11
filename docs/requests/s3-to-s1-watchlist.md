# S3 to S1: the watchlist tables and rewind

Migration `006_watchlist.sql` (S3) adds three tables.

| Table | Virtual-time column | Rewind |
|---|---|---|
| `watch_items` | `first_seen_at` | `DELETE ... WHERE first_seen_at > cutoff`, then call `revert_after` |
| `watch_seen` | `seen_at` | `DELETE ... WHERE seen_at > cutoff` |
| `llm_cache` | none | Not derived: model answers are a pure function of their inputs. Reset and rewind keep it. Add it to `KNOWN_APP_TABLES` in `test_rewind.py` |

The reverting function: `app.learning.watch.revert_after(conn, cutoff) -> int` (file `api/app/learning/watch.py`, S3's).
Call it in `rewind` after the extra tables are trimmed. It puts every watch item dismissed or promoted after `cutoff` back
to `suspected` (clears `dismissed_at`, `dismissed_reason`, `disproved_by_item_id`, `promoted_at`, `promoted_incident_id`)
and sets `last_checked_at` back to `cutoff`.

S3's PR adds `("watch_items", "first_seen_at")` and `("watch_seen", "seen_at")` to `RESET_AND_REWIND_EXTRA` once #82 is on
`dev`, and the call to `revert_after` if you want it there; otherwise you add the call in #82.

`/api/opportunities` is computed (S2): nothing to do.
