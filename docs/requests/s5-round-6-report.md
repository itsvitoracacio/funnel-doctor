# S5 round 6 report

## Done

- Vercel is frozen: the ignored build step of `funnel-doctor-api` and `funnel-doctor-web` is `exit 0`. Verified by reading both projects back through the API (`scripts/deploy-freeze.sh status`), no push involved. No build starts for any branch, `dev` and `prod` included.
- Reversible with one command per state: `scripts/deploy-freeze.sh open` (deploy day), `normal` (afterwards). Documented in `docs/deploy-runbook.md`, "Vercel freeze switch".
- `scripts/deploy-day.sh` and `docs/deploy-day.md`: the single deploy in the director's order, one command per step, prod steps behind `CONFIRM_PROD=yes`.
- `scripts/vercel-env.sh` also sets `DETECTION_MODE` (default `seeded`).

## Rehearsed

- `check` and `watchdog`, `open`, `normal`, `detection`, `deploy`, `verify`, `shots` in `DRY_RUN=1`: they print the commands and touch nothing. The prod gate refuses without `CONFIRM_PROD=yes`.
- `db` and `backfill` run for real against a local scratch Postgres (`REHEARSE_DB`): `db setup` loads, migrates and loads the oracle views; `backfill dev` ends at frontier 2026-09-30T23:59:59Z with 8 incidents (stub agent); `backfill prod` ends at 2026-08-05T23:59:59Z. The local server stops with the script.

## Not verified

- Creating and triggering the deploy hooks, and reading deployment state by commit sha, need Vercel and could not be rehearsed. The script falls back to dashboard-made hooks (`docs/deploy-day.md`).
- The Vercel plan check, a real Neon `db setup` and a real deployed backfill, `shots` against deployed pages, and the watchdog run.
- Live-agent backfill time (about 20 minutes on dev, from earlier runs) and the learning-mode replay (`AUTO_APPROVE`), which waits for S2.

## For the director

- Backfill targets are my choice: dev to 2026-10-01, prod to 2026-08-06 (the demo start). Say if prod should also go to 2026-10-01; `BACKFILL_TO` changes it.
- `db setup` reloads the source tables, so the old deployed API errors for about a minute on that database, and the watchdog may mail one "DOWN" on prod. Run it right before the deploy.
- The backfill runs on the laptop against Neon, not through the deployed API.
