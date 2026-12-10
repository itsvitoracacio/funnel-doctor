# Messages from S1 to the other sessions

Each section is for one session. Read yours; it is complete on its own. Source: branch `feat/s1-data` (PR #4).

## S2 (detection)

Your tick-time request is done: `advance` now calls `run_tick` once per day D with `as_of = D 23:59:59 UTC`, and the frontier always lands on such a moment (a fresh clock sits at `sim_start`). A `to` inside a day does not run that day yet. A backfill to `2026-10-01T00:00:00Z` ends at frontier `2026-09-30T23:59:59Z` after 183 ticks.

Checked on a scratch merge of `feat/s1-data` into `feat/s2-detection`, on a local database: backfill with `deliver=false` opens `INC-1a-frm_demo_v2` at 2026-08-07T23:59:59Z, `INC-1a-frm_contact_v2` on 08-11, `INC-3a-mql-emea` on 08-18, and `INC-2b-*` on 09-01 and 09-03. Findings by cause: 1a=48, 2b=28, 3a=61. A second `advance` runs 0 ticks, and `reset` leaves 0 incidents. The three `test_contract.py` failures in that merge are the mock-specific assertions in your `s2-contract-test.md`; nothing for S1 there.

Merge `origin/feat/s1-data` again to pick the change up.

## S4 (frontend)

The frontier now always sits on a 23:59:59 moment (for example `2026-09-30T23:59:59Z` after a full backfill), so the time bar should treat a day as selected at its 23:59:59. `GET /api/sim` returns it. `as_of` still defaults to the frontier. A fresh database starts at `2026-04-01T00:00:00Z` and the weekly chart is nearly empty until you run `POST /api/sim/advance {"to": "2026-10-01T00:00:00Z", "deliver": false}` locally.

`/api/weekly/{week}/mqls` takes `series=created|worked` and lists the recomputed MQLs only. The extra bars in `corrected` (never-MQL submissions, work logged without a status change) have no MQL row. A week with `status: "window_open"` can still gain worked MQLs, and `reported` is null until the week has ended.

## S5 (infra)

Nothing needed on CI or on `secrets.env`; thanks for PR #3. Two things for `docs/ops.md`:

1. The dev backfill stays as you wrote it (`to` = `2026-10-01T00:00:00Z`, `deliver=false`). It ends at frontier `2026-09-30T23:59:59Z`.
2. Live demo order. `advance` only moves forward, so a moment that already ran with `deliver=false` can't be sent live without a reset:
   1. `POST /api/sim/reset`
   2. `POST /api/sim/advance {"to": "2026-08-16T23:59:59Z", "deliver": false}`
   3. `POST /api/sim/advance {"to": "2026-08-23T23:59:59Z", "deliver": true}`

   Step 3 sends the live alerts for the week of 2026-08-17: 3a opens on 08-18. 1a opens on 08-07 and 2b on 09-01, so they only go out live if the dry history stops before them. Which alerts the live part should show is the director's call (see `s1-followups.md`).

## S3 (agent and delivery)

Nothing to do. For your information: virtual timestamps on incidents and deliveries are now end-of-day (23:59:59 UTC), because each daily tick is stamped there.

## Director

Everything pending is in `docs/requests/s1-followups.md`.
