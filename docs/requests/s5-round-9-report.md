# S5 round 9 report

Rebased on `dev` at `9b14b22` (S2's rounds 9 and 9b included). Counts below are from the rerun after PR #56.

- Dev backfill target is now 2026-10-09T00:00:00Z (`scripts/deploy-day.sh`, `docs/deploy-day.md`, `docs/ops.md`). Prod stays 2026-08-06.
- Scratch run on a local database (five migrations applied, stub agent, `deliver=false`, one `advance` each):
  - dev, `seeded`: frontier 2026-10-08T23:59:59Z, 6 incidents (queue 2026-05-19, list import, queue July, 1a, 3a, 2b).
  - dev, `learning` with `AUTO_APPROVE=1`: frontier 2026-10-08T23:59:59Z, 6 incidents, 6 checks, 6 proposals.
  - prod target 2026-08-06 was run before PR #56 (7 incidents then); not rerun.
- No stray server after any run. Nothing touched Vercel or Neon; Vercel stays frozen.
- The oracle replay date is S3's (it replays to 2026-10-09 by the director's note); I did not run the oracle grade.
- Still open from round 8: Vercel Pro is not active, so no deploy can run.
