# S1 follow-ups for the director

PR #4 (`feat/s1-data` into `dev`) is open. These are the things that remain after it, with an owner for each.

## Decisions for the director

- [ ] Verify at `as_of=2026-09-30T00:00Z` shows 26 of 26 weeks, because the last week ends at sim_end (2026-10-01). 27 of 27 holds from `as_of=2026-10-01`. Confirm, or ask S1 to change the "week ended" rule.
- [ ] `/api/weekly/verify` compares the team's final figures with a recomputation over each MQL's full response window, not cut at `as_of`. Weeks still open say so in `note`. Confirm.
- [ ] `advance` ends exactly at `to` (daily ticks, then one partial tick). `sim.reset` and `db.sh reset-state` keep `heartbeats`. Confirm.

## Merge and integration

- [ ] Merge order: PR #4 first, then S2. S3, S4 and S5 rebase on `dev` afterwards.
- [ ] After S2 merges: run `POST /api/sim/advance {"to": "2026-10-01T00:00:00Z", "deliver": false}` locally with the real `run_tick`, and check the counts against the oracle (1a=48, 2b=28, 3a=61). Until then `advance` is tested only against the stub and fakes.
- [ ] After S2 merges: run the same backfill on Neon dev. S5 adds it to `docs/ops.md`.

## Infra (S5)

- [ ] Postgres service in the CI `api` job (`docs/requests/s1-ci-postgres.md`). Until then `test_contract.py` fails in CI.
- [ ] Quote the values in `~/.config/funnel-doctor/secrets.env` (line 1 has an unquoted `&`, so `source` fails).
- [ ] Add the live-demo order below to `docs/ops.md`.

## Live demo order

`advance` only moves forward, so a moment that already ran with `deliver=false` can't be sent live without a `reset`.

1. `POST /api/sim/reset`
2. `POST /api/sim/advance {"to": "2026-08-16T00:00:00Z", "deliver": false}`
3. `POST /api/sim/advance {"to": "2026-08-24T00:00:00Z", "deliver": true}` (alerts for the week of 2026-08-17 go out)
4. Optional: `advance` to `2026-10-01` with `deliver=false`.

## Not verified

- The 500 ms limit on the weekly endpoints holds locally (12 to 48 ms). Against Neon dev from a laptop one test took about 1.4 s. Not measured from Vercel.
- Nothing was run against Neon prod.
