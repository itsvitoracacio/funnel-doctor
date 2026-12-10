# S1 follow-ups for the director

PR #4 (`feat/s1-data` into `dev`) is open. These are the things that remain after it, with an owner for each. Messages for the other sessions are in `s1-messages.md`.

## Decisions for the director

- [ ] Weekly verification shows 27 of 27 weeks once `as_of` reaches 2026-09-30T23:59:59Z, which is the frontier after a full backfill. At `2026-09-30T00:00Z` it shows 26 of 26, because the last week ends with the data. Confirm, or change the rule.
- [ ] `/api/weekly/verify` compares the team's final figures with a recomputation over each MQL's full response window, not cut at `as_of`. Weeks still open say so in `note`. Confirm.
- [ ] Each daily tick is stamped 23:59:59 UTC and the frontier lands on such moments (S2's request, done). `sim.reset` and `db.sh reset-state` keep `heartbeats`. Confirm.
- [ ] Live demo: which alerts should go out live? With history up to 2026-08-16 and live from there, the week of 2026-08-17 sends 3a (opens 08-18). 1a opens 08-07 and 2b on 09-01. To show 1a live too, the dry history has to stop before 2026-08-07.
- [ ] `test_contract.py` still has the mock-specific assertions S2 describes in `s2-contract-test.md` (they fail with a database). Director owns that file.

## Merge and integration

- [ ] Merge PR #4 first, then S2 (S5's PR #3 is independent). S3 and S4 rebase on `dev` afterwards.
- [ ] After the merges, run the dev backfill from `docs/ops.md` on Neon dev. S5 runs it.
- [ ] Re-check CI on `dev`: the Postgres service from S5's PR #3 with S1's and S2's tests.

## Live demo order

`advance` only moves forward, so a moment that already ran with `deliver=false` can't be sent live without a reset.

1. `POST /api/sim/reset`
2. `POST /api/sim/advance {"to": "2026-08-16T23:59:59Z", "deliver": false}`
3. `POST /api/sim/advance {"to": "2026-08-23T23:59:59Z", "deliver": true}`
4. Optional: advance to `2026-10-01T00:00:00Z` with `deliver=false`.

## Verified

- S1 and S2 merged on a scratch tree, local database: a full backfill gives 1a=48, 2b=28, 3a=61, 1a opens on 2026-08-07.

## Not verified

- The 500 ms limit on the weekly endpoints holds locally (12 to 48 ms). Against Neon dev from a laptop one test took about 1.4 s. Not measured from Vercel.
- Nothing was run against Neon prod, and no live delivery (`deliver=true`) was run through the real engine.
