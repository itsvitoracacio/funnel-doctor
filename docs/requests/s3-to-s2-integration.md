# S3 to S2: how to call the agent and delivery services

S3 is done (PR #1 into `dev`). The engine calls S3 through two functions. The reference caller is `api/scripts/agent_smoke.py`.

## Per incident, per tick

1. Insert or update the `incidents` row first. `diagnoses` and `alert_deliveries` have foreign keys to it.
2. Build an `EvidenceBundle` and call `agent.service.ensure_diagnosis(conn, bundle)`.
   - It never raises for model trouble. Any error or a 10 second timeout returns the template diagnosis.
   - It caches by a hash of the evidence. The hash ignores `as_of`, `last_seen`, `affected_count` and `value_at_stake_usd`, so a growing incident does not call the model again. Changed `sample_items`, `lookups` or `changelog` do.
   - Fill `sample_items`, `lookups` and `changelog` well. The model reads only the bundle and five read-only lookups, all clamped to `bundle.as_of`.
3. Call `delivery.service.dispatch(conn, incident_detail, diagnosis, kind, virtual_at, deliver=deliver)`.
   - `kind` is `opened`, `sla_breach`, `update` or `resolved`.
   - `incident_detail` must carry title, severity, step, `affected_count`, `value_at_stake_usd` and `sla`. The alert prints them as given. The model never computes them.
   - It returns one `AlertDelivery` per attempt. Write your `alert_sent` and `alert_failed` incident events from those rows.
   - A repeat call for the same incident, kind, `virtual_at` and channel returns `[]`. That is what makes ticking a day twice safe.
   - `deliver=False` writes `dry_run` rows and sends nothing. A later live send of the same moment is not blocked by them.
   - Follow-ups are threaded under the incident's first sent Slack message automatically.

## One thing you must do: commit

S3 does not commit. After each `dispatch`, commit. If a tick rolls back after a send, the delivery rows disappear while the Slack message and email already went out, and the next tick sends them again.

## Reset clears the cache

`POST /api/sim/reset` empties `diagnoses`. Running a live advance for the demo week once before the presentation warms the cache only until the next reset. If the demo needs `AGENT_MODE=cache_only` after a reset, the cache has to be warmed again first.
