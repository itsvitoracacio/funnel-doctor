# Deploy day

One deploy, in this order. Every step is a command of `scripts/deploy-day.sh`; `DRY_RUN=1` prints what a step would do without touching Vercel, Neon or GitHub. Prod steps refuse to run without `CONFIRM_PROD=yes`, which is set only after Vitor says yes.

Vercel is frozen until the director says go (`scripts/deploy-freeze.sh`, see `docs/deploy-runbook.md`). The team is on the Hobby plan today, so step 0 is not done and `check` fails until it is. On Hobby the deployment limit blocks every deploy until about 16:51 UTC on 2026-12-11 (`docs/ops.md`).

## Order

| # | Who | Step | Command | Done when |
|---|---|---|---|---|
| 0 | Vitor | Upgrade the Vercel team to Pro (Settings, Billing) | dashboard | `check` prints `Vercel plan: pro` |
| 1 | S5 | Tools, secrets, branch heads, freeze state | `scripts/deploy-day.sh check` | every line says `ok` |
| 2 | S5 | Let `dev` and `prod` build | `scripts/deploy-day.sh open` | both projects say OPEN |
| 3 | S5 | New tables in the Neon dev database | `scripts/deploy-day.sh db dev` | `source tables loaded`, every migration applied |
| 4 | Director | Pick the detection mode: `seeded` or `learning` | tell S5 | one word |
| 5 | S5 | Set it in both API projects | `scripts/deploy-day.sh detection <mode>` | `set DETECTION_MODE` for dev and prod |
| 6 | S5 | Deploy `dev` (both projects) | `scripts/deploy-day.sh deploy dev` | both READY on the head commit, `/api/health` shows that commit |
| 7 | S5 | Backfill dev, `deliver=false`, with the same mode as step 5 | `DETECTION_MODE=<mode> scripts/deploy-day.sh backfill dev` (learning: add `AUTO_APPROVE=1`) | frontier 2026-10-08T23:59:59Z, incident count printed |
| 8 | S5 | Deep health and pages on dev | `scripts/deploy-day.sh verify dev`, then `shots dev` | 200, `env.app_env` is `dev`, every screenshot viewed |
| 9 | Vitor | Look at dev, then say yes or no for prod | the dev web URL | a yes |
| 10 | S5 | Same for prod | `CONFIRM_PROD=yes` on `db prod`, `deploy prod`, `backfill prod`, `verify prod`, `shots prod` | as steps 3 to 8, `app_env` is `prod`, frontier 2026-08-05T23:59:59Z (the demo start) |
| 11 | S5 | Point the watchdog at the deployed URLs and run it once | `CONFIRM_PROD=yes scripts/deploy-day.sh watchdog` | the run succeeds |
| 12 | S5 | Back to the normal build step | `scripts/deploy-day.sh normal` | both projects say normal |

Steps 7 and 10's backfill can run at the same time in two terminals (dev and prod use different ports). Never start a second backfill against the same database.

## What to know

- Backfill runs on the laptop; Vercel is not involved. The script starts the merged code locally against the Neon URL with `DELIVERY_MODE=dry_run`, sends `reset` and one `advance` with `deliver=false`, and stops the server. A function has a time limit, a live-agent backfill takes about 20 minutes, and an interrupted `advance` keeps what it committed, so the script polls the frontier and never calls again. LangSmith traces go to `funnel-doctor-<env>`.
- Backfill targets. Dev goes to 2026-10-09T00:00:00Z, the end of the replay (the last tick is 2026-10-08 23:59:59 UTC), so every incident the oracle counts exists. Prod stops at 2026-08-06, the demo start, so the live advance on stage has something to show. Change either with `BACKFILL_TO`.
- `db setup` reloads the source tables. It drops and recreates them from `packet/`, applies every migration (idempotent) and loads the `rc` views. For about a minute the old deployed API on that database errors, and on prod the watchdog may send one "DOWN" email. Run it just before the deploy.
- Detection mode and the backfill. The backfill reads `DETECTION_MODE` from its own environment (Vercel's value is invisible to it), so pass the same word as step 5 or the database and the deployed API disagree. Learning mode needs `AUTO_APPROVE=1` so the replay approves its own proposals. Rehearsed on a local database with the stub agent, frontier 2026-10-08T23:59:59Z: `seeded` gives 10 incidents, `learning` gives 6 incidents, 6 checks and 6 proposals.
- Rollback. `scripts/deploy-freeze.sh freeze` stops new builds. Prod: Vercel dashboard, Deployments, the previous deployment, Instant Rollback. Dev: redeploy the previous dev deployment from the dashboard. The database is not rolled back; `db setup` and a backfill rebuild it.
- First use on deploy day. The deploy-hook calls in step 6 follow Vercel's documented trigger URL, but creating the hook through the API could not be rehearsed without touching Vercel. If the script says it could not, make the hook in the dashboard (Settings, Git, Deploy Hooks, branch `dev` or `prod`) and rerun with `DEPLOY_HOOK_API_URL` and `DEPLOY_HOOK_WEB_URL` set.

## Run sheet

Replace `MODE` with `seeded` or `learning`. For `learning`, put `AUTO_APPROVE=1` before each backfill. The prod lines wait for Vitor's yes.

```bash
scripts/deploy-day.sh check
scripts/deploy-day.sh open
scripts/deploy-day.sh db dev
scripts/deploy-day.sh detection MODE
scripts/deploy-day.sh deploy dev
DETECTION_MODE=MODE scripts/deploy-day.sh backfill dev
scripts/deploy-day.sh verify dev && scripts/deploy-day.sh shots dev

export CONFIRM_PROD=yes
scripts/deploy-day.sh db prod
scripts/deploy-day.sh deploy prod
DETECTION_MODE=MODE scripts/deploy-day.sh backfill prod
scripts/deploy-day.sh verify prod && scripts/deploy-day.sh shots prod
scripts/deploy-day.sh watchdog
scripts/deploy-day.sh normal
```
