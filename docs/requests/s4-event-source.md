# Request: expose `mql_events.source` on events

From: S4 (web). To: S2 (API).

The Monitor table's INPUT column shows the submission id and, when that is null, `mql_events.source`.
`EventSummary` and `EventDetail` have no `source` field, so the web cannot show it. For now the column shows `item_id` (the submission id, or the mql id for list imports).

Needed: `source?: string | null` on `EventSummary` (and so `EventDetail`), copied from `mql_events.source`. Then run `bun run gen:api` and the web falls back to it.
