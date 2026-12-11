# S5 round 9 report

Rebased on `dev` at `9d704a0` (S2's round 9 included).

- Dev backfill target is now 2026-10-09T00:00:00Z (`scripts/deploy-day.sh`, `docs/deploy-day.md`, `docs/ops.md`). Prod stays 2026-08-06.
- Scratch run on a local database (five migrations applied, stub agent, `deliver=false`, one `advance` each):
  - dev, `seeded`: frontier 2026-10-08T23:59:59Z, 10 incidents.
  - dev, `learning` with `AUTO_APPROVE=1`: frontier 2026-10-08T23:59:59Z, 6 incidents, 6 checks, 6 proposals.
  - prod target 2026-08-06: frontier 2026-08-05T23:59:59Z, 7 incidents.
- No stray server after any run. Nothing touched Vercel or Neon; Vercel stays frozen.
- The oracle replay date is S3's (it replays to 2026-10-09 by the director's note); I did not run the oracle grade.
- Still open from round 8: Vercel Pro is not active, so no deploy can run.
