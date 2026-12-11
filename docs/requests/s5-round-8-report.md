# S5 round 8 report

## 1. Is `docs/deploy-day.md` still correct against `dev`

Checked against `dev` at `fd41737`. The steps hold; four things were stale or missing and are fixed in this PR.

- Step 0 assumed Pro. It is not active (item 2), and `check` now fails unless the team plan is `pro`.
- The learning loop is in `dev` (migration `003_learning.sql`, `detection_mode`, `auto_approve`). The backfill reads `DETECTION_MODE` from its own environment, so it could disagree with the mode set in Vercel. The doc now says to pass the same word to both, and the backfill prints the mode it runs with.
- `db setup` applies all three migrations (001 to 003); `db.sh reset-state` now also empties `proposals` and `checks`. No new dependency, no new environment variable, and no change to `vercel.json`, `web/package.json` or the workflows since the last check.
- A run sheet with every command in order is at the end of the doc.

Found and fixed while rehearsing: the local backfill server could outlive the script by a few seconds, so an immediate second backfill failed. The script now waits for it to stop and refuses to start if something already answers on its port.

## 2. Vercel Pro

No. The team `vitors-projects-eb8f3cc9` reports plan `hobby`, status `active` (read only, `GET /v2/teams/{id}`). Both projects have Fluid compute and the ignored build step `exit 0` (frozen). The latest `dev` commit status still reads "Deployment rate limited, retry in 24 hours" for the API; the limit set at 16:51 UTC on 2026-12-10 ends about 16:51 UTC on 2026-12-11, which is after the 06:00 (UTC-3) presentation.

Vitor must upgrade to Pro (Settings, Billing) before any deploy. Whether the upgrade lifts today's rate limit at once is not documented and I could not test it without a deploy. If the first deploy after the upgrade is still rate limited, plan B is `docs/deploy-runbook.md` (Render and Netlify), which needs the accounts created first.

## 3. Prepared, not run

Every step is in `scripts/deploy-day.sh`; the run sheet is in `docs/deploy-day.md`. Rehearsed on a local scratch database:

- `db dev`: three migrations apply, oracle views load.
- `backfill dev` in `seeded` mode: frontier 2026-09-30T23:59:59Z, 8 incidents. In `learning` mode with `AUTO_APPROVE=1`: 6 incidents, 6 checks, 6 proposals (stub agent). Three runs back to back, no stray server.
- All Vercel, Neon and GitHub steps in `DRY_RUN=1`.

Not verified: deploy hooks, a real Neon run, a live-agent backfill time, screenshots of deployed pages, the watchdog run.

Nothing deploys until the director says go at 04:00; Vercel stays frozen until then.
