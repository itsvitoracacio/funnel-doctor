# Deploy day

One deploy, in this order. Every step is a command of `scripts/deploy-day.sh`; `DRY_RUN=1` prints what a step would do without touching Vercel, Neon or GitHub. Prod steps refuse to run without `CONFIRM_PROD=yes`, which is set only after Vitor says yes.

Vercel is frozen until the director says go (`scripts/deploy-freeze.sh`, see `docs/deploy-runbook.md`).

## Order

| # | Who | Step | Command | Done when |
|---|---|---|---|---|
| 0 | Vitor | Upgrade the Vercel team to Pro (Settings, Billing) | dashboard | the plan shows Pro |
| 1 | S5 | Tools, secrets, branch heads, freeze state | `scripts/deploy-day.sh check` | every line says `ok` |
| 2 | S5 | Let `dev` and `prod` build | `scripts/deploy-day.sh open` | both projects say OPEN |
| 3 | S5 | New tables in the Neon dev database | `scripts/deploy-day.sh db dev` | `source tables loaded`, every migration applied |
| 4 | Director | Pick the detection mode (`seeded` unless the learning loop is verified) | tell S5 | one word |
| 5 | S5 | Set it in both API projects | `scripts/deploy-day.sh detection <mode>` | `set DETECTION_MODE` for dev and prod |
| 6 | S5 | Deploy `dev` (both projects) | `scripts/deploy-day.sh deploy dev` | both READY on the head commit, `/api/health` shows that commit |
| 7 | S5 | Backfill dev, `deliver=false` | `scripts/deploy-day.sh backfill dev` | frontier 2026-09-30T23:59:59Z, incident count printed |
| 8 | S5 | Deep health and pages on dev | `scripts/deploy-day.sh verify dev`, then `shots dev` | 200, `env.app_env` is `dev`, every screenshot viewed |
| 9 | Vitor | Look at dev, then say yes or no for prod | the dev web URL | a yes |
| 10 | S5 | Same for prod | `CONFIRM_PROD=yes` on `db prod`, `deploy prod`, `backfill prod`, `verify prod`, `shots prod` | as steps 3 to 8, `app_env` is `prod`, frontier 2026-08-05T23:59:59Z (the demo start) |
| 11 | S5 | Point the watchdog at the deployed URLs and run it once | `CONFIRM_PROD=yes scripts/deploy-day.sh watchdog` | the run succeeds |
| 12 | S5 | Back to the normal build step | `scripts/deploy-day.sh normal` | both projects say normal |

Steps 7 and 10's backfill can run at the same time in two terminals (dev and prod use different ports). Never start a second backfill against the same database.

## What to know

- Backfill runs on the laptop, not on Vercel. The script starts the merged code locally against the Neon URL with `DELIVERY_MODE=dry_run`, sends `reset` and one `advance` with `deliver=false`, and stops the server. A function has a time limit, a live-agent backfill takes about 20 minutes, and an interrupted `advance` keeps what it committed, so the script polls the frontier instead of calling again. LangSmith traces go to `funnel-doctor-<env>`.
- Backfill targets. Dev goes to 2026-10-01 (the whole history, so every incident the oracle counts exists). Prod stops at 2026-08-06, the demo start, so the live advance on stage has something to show. Change either with `BACKFILL_TO`.
- `db setup` reloads the source tables. It drops and recreates them from `packet/`, applies every migration (idempotent) and loads the `rc` views. For about a minute the old deployed API on that database errors, and on prod the watchdog may send one "DOWN" email. Run it just before the deploy.
- Learning mode replay: `AUTO_APPROVE=1 scripts/deploy-day.sh backfill dev` sends `auto_approve=true`.
- Rollback. `scripts/deploy-freeze.sh freeze` stops new builds. Prod: Vercel dashboard, Deployments, the previous deployment, Instant Rollback. Dev: redeploy the previous dev deployment from the dashboard. The database is not rolled back; `db setup` and a backfill rebuild it.
- First use on deploy day. The deploy-hook calls in step 6 follow Vercel's documented trigger URL, but creating the hook through the API could not be rehearsed without touching Vercel. If the script says it could not, make the hook in the dashboard (Settings, Git, Deploy Hooks, branch `dev` or `prod`) and rerun with `DEPLOY_HOOK_API_URL` and `DEPLOY_HOOK_WEB_URL` set.
