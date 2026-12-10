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

## Grouped alerts: `dispatch_batch`

`delivery.service.dispatch_batch(conn, items, virtual_at, deliver=True)`. `items` is a list of `(incident_detail, diagnosis)` for the P2 incidents that opened on the same tick.

- Send P1 `opened` alerts with `dispatch`, one per incident. Send the tick's P2 `opened` incidents in one `dispatch_batch` call. SLA-breach and resolved follow-ups stay per incident with `dispatch`.
- It sends one Slack message and one email that list every incident with its diagnosis, SLA, count and value.
- It writes one `alert_deliveries` row per incident and channel, kind `opened`. Every row of a channel carries the same `external_ref` and the same `payload.batch` list of incident ids.
- A later `dispatch` follow-up for any of those incidents threads under the batch Slack message.
- It returns the written `AlertDelivery` rows. Write each incident's `alert_sent` or `alert_failed` event from its own rows.
- A repeat call for the same moment returns `[]`. If only some incidents were already delivered on a channel, the message lists only the others.
- One item is sent with `dispatch`. An empty list returns `[]`.
- A Slack failure still sends the email, and each incident gets its own `failed` and `sent` row.
- `deliver=False` or `DELIVERY_MODE=dry_run` writes `dry_run` rows and sends nothing.
- The Slack message lists up to 20 incidents and says how many more are in the email.

## One thing you must do: commit

S3 does not commit. After each `dispatch` and each `dispatch_batch`, commit. If a tick rolls back after a send, the delivery rows disappear while the Slack message and email already went out, and the next tick sends them again.

## Reset clears the cache

`POST /api/sim/reset` empties `diagnoses`. Running a live advance for the demo week once before the presentation warms the cache only until the next reset. If the demo needs `AGENT_MODE=cache_only` after a reset, the cache has to be warmed again first.
