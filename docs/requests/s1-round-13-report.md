# S1 round 13 report: `POST /api/sim/rewind`

Branch `feat/s1-round-13`, one PR into `dev`. Round 13 gave S1 one item.

## What it does

`POST /api/sim/rewind {to}` returns the new `SimState`. The frontier lands on 23:59:59 UTC of day `to`. It works in every environment (no `APP_ENV` gate). It answers 409 when the end of day `to` is at or after the frontier, and 422 when `to` is before `sim_start`. Concurrent calls queue on the `sim_state` row lock, like `advance`.

In one transaction it erases:

- incidents opened after the day, with their findings, timeline, diagnoses and deliveries
- findings written by a later tick, events and deliveries stamped after the day
- proposals and checks made after the day (and proposals that belong to an erased incident)

It puts back, for what survives:

- an acknowledgement or resolution after the day (`acknowledged_*`, `resolved_*`, `resolution_kind`, `monitoring_until`)
- title, member list, severity and SLA the engine changed after the day
- proposal decisions taken after the day: the proposal is undecided again and its check goes back to `proposed` (or stays `active` / `retired` when that decision was taken before the day)

Heartbeats and source tables are untouched. Advancing again re-runs the erased days and sends their alerts again.

## One thing to know: migration 006

Dates alone cannot say which tick wrote a row. A form that joins an incident group on 08-11 brings findings dated 08-07, and the engine changes a group's title and members in place with no record of the old ones. `api/migrations/006_rewind_support.sql` adds two things so the database records this itself: `incident_findings.recorded_after` (the frontier when the row was written) and `incident_revisions` (the old title, members, severity and SLA, written by a trigger when the engine changes them). No engine code changed.

**Every database needs `scripts/db.sh migrate <url>` before rewind is called** (Neon dev included). Without it the endpoint fails with a database error. Rows written before the migration have no stamp and fall back to the finding's own date.

## Verified

- Full API suite on my local database: 236 passed, ruff check and format clean.
- `api/tests/test_rewind.py` (13 tests), against the real engine:
  - advance to 08-20, rewind to 08-17, advance to 08-20 again: same incident ids, findings, diagnosis cache keys, deliveries and events as the first pass. This is the test the brief asked for.
  - after advancing to 09-03, rewinding to 08-20 and then to 08-07 leaves exactly what a fresh pass to 08-07 leaves, row for row (incidents, findings, events, diagnoses, deliveries, proposals, checks). Group members and titles are part of that comparison.
  - the same in learning mode (stub agent), after approving a proposal later than the day, after rejecting one later than the day, and with a decision taken before the day (kept).
  - refusals (409, 422, nothing changes), acknowledgement and resolution undone, the HTTP endpoint, re-sent alerts.
  - a guard that fails when a table appears that the rewind does not know (see below).
- Each of four deliberate breaks of the rewind turned its tests red (findings by date only, alerts not erased, incident history not restored, proposals not reverted).
- Outside the suite, at four cutoffs (04-10, 08-07, 08-20, 09-03), rewinding from the full run to 10-08 and then comparing with a fresh pass matched everywhere, chained rewinds included.
- `docs/openapi.json` and `web/lib/api-types.ts` regenerated.

## Not verified, or not done

- **The watchlist.** The tables do not exist on `dev` yet, so the rewind cannot erase them. The rewind has a list for them (`RESET_AND_REWIND_EXTRA` in `api/app/sim/clock.py`) and a test that fails when an unknown table appears, so S3's PR cannot merge green without teaching it. Request: `docs/requests/s1-to-s3-rewind-tables.md`. `reset` has the same gap; it uses the same list.
- **`RewindRequest`** is defined in `api/app/routers/sim.py`, because `schemas.py` is the director's. Move it there if you prefer; the shape is `{to: datetime}`.
- **`/api/opportunities`** is a new endpoint with no table behind it as far as I can tell. If S3 stores a per-week table, it needs the same line.
- **`deliver=true`** after a rewind was not run: the tests use `deliver=False`, which writes `dry_run` rows. Both go through the same `alert_deliveries` rows and the same already-sent check, but I did not send a real Slack message.
- **Neon.** Nothing was run against Neon dev or prod. Local database only.
- The web side was not touched beyond the generated types; the typecheck of `web/` was not run by me.
