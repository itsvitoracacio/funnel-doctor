# Operations

## Architecture

```mermaid
flowchart LR
  GH[GitHub: feat/* -> dev -> prod] -->|push dev| VD[Vercel preview: web + api]
  GH -->|push prod| VP[Vercel production: web + api]
  VD --> ND[(Neon funnel-doctor-dev)]
  VP --> NP[(Neon funnel-doctor-prod)]
  VD & VP --> EXT[Slack, OpenAI, LangSmith, Resend]
  WD[GitHub Actions watchdog, every 5 min] -->|POST /api/health/deep| VD
  WD -->|POST /api/health/deep| VP
  WD -.->|on failure, direct| RS[Resend email to owner]
```

The watchdog does not depend on the app, Slack or Vercel: it is a scheduled workflow that calls the API and, when the call fails, emails through the Resend API itself.

## Environments

| | dev | prod |
|---|---|---|
| Git branch | `dev` | `prod` |
| Vercel API project | `funnel-doctor-api`, Preview, branch `dev` | `funnel-doctor-api`, Production |
| Vercel web project | `funnel-doctor-web`, Preview, branch `dev` | `funnel-doctor-web`, Production |
| API URL | `https://funnel-doctor-api-git-dev-vitors-projects-eb8f3cc9.vercel.app` | `https://funnel-doctor-api.vercel.app` |
| Web URL | `https://funnel-doctor-web-git-dev-vitors-projects-eb8f3cc9.vercel.app` | `https://funnel-doctor-web.vercel.app` |
| Database | Neon `funnel-doctor-dev` (+ `rc` oracle views) | Neon `funnel-doctor-prod` (no oracle views) |
| `APP_ENV` | `dev` | `prod` |
| LangSmith project | `funnel-doctor-dev` | `funnel-doctor-prod` |
| `AGENT_MODE` / `DELIVERY_MODE` | `live` / `live` | `live` / `live` |

Other preview branches (`feat/*`) get no `DATABASE_URL` and no keys: they build, answer `/api/health`, and fail `/api/health/deep` on purpose. They cannot reach either database.

Variables are set by `scripts/vercel-env.sh` (reads `~/.config/funnel-doctor/secrets.env`, writes Production and Preview-branch-`dev` scopes). Re-run it after changing a secret, then redeploy.

## Secrets map (names only)

| Name | Where it lives | Used by |
|---|---|---|
| `NEON_DEV_URL`, `NEON_PROD_URL` | local secrets file | `scripts/db.sh`, `scripts/vercel-env.sh`; become `DATABASE_URL` per environment |
| `DATABASE_URL`, `APP_ENV`, `AGENT_MODE`, `DELIVERY_MODE`, `WEB_ORIGINS` | Vercel api project | API |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_TRACING` | Vercel api project | agent, deep health |
| `SLACK_BOT_TOKEN`, `SLACK_ALERT_CHANNEL`, `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | Vercel api project | delivery, deep health |
| `NEXT_PUBLIC_API_URL`, `APP_ENV` | Vercel web project | web (build time) |
| `RESEND_API_KEY`, `ALERT_EMAIL_TO` | GitHub Actions secrets | watchdog email |
| `VERCEL_AUTOMATION_BYPASS` | GitHub Actions secret | watchdog, only while previews are protected |
| `DEV_API_URL`, `PROD_API_URL` | GitHub Actions variables (not secret) | watchdog targets |

## Deep health and the watchdog

`POST /api/health/deep?source=<who>` checks, in parallel with a 4 s timeout each:

| Check | Required when |
|---|---|
| `db`: `SELECT count(*) FROM mql_events` | always |
| `slack`: `auth.test` | `DELIVERY_MODE=live` |
| `openai`: `GET /v1/models/<model>` | `AGENT_MODE=live` |
| `langsmith`: `GET /api/v1/info` | never (reported only) |

It writes a `heartbeats` row and returns 200, or 503 when a required check fails. `GET /api/health/heartbeats` lists the latest rows.

`.github/workflows/watchdog.yml` runs every 5 minutes for `dev` and `prod`. A run fails and emails the owner when the call returns anything but 200 with `ok:true`, or does not answer in 25 s. Scheduled workflows run only from the default branch (`prod`), so the schedule starts after the first `dev` to `prod` merge; `workflow_dispatch` works from any branch that has the file.

### Watchdog email: runbook

Subject `[Funnel Doctor] <dev|prod> is DOWN`. The body names the reason and the failing checks.

1. Open the run link in the email and read the `Deep health` step: HTTP code and body.
2. Match the failing check:
   - `db`: Neon is down or `DATABASE_URL` is wrong. Check the Neon console, then Vercel project settings, Environment Variables.
   - `slack`: token revoked or workspace problem. Alerts fall back to email; fix the token, run `scripts/vercel-env.sh`, redeploy.
   - `openai`: key invalid or quota used up. The agent falls back to template diagnoses, so alerts still go out.
   - no response or HTTP 5xx with no body: the deployment itself is broken. Open Vercel, Deployments, read the runtime logs, then roll back.
3. After the fix, run the watchdog by hand (Actions, watchdog, Run workflow) and confirm green.

## Roll back

- Fast: Vercel, project, Deployments, pick the last good production deployment, Promote to Production (or `bunx vercel rollback` from `api/` or `web/`). No git change needed.
- Permanent: `git revert <sha>` on `dev`, PR into `dev`, PR `dev` into `prod`.
- Database changes: migrations are idempotent and only add. To reset derived state: `scripts/db.sh reset-state <url>`.

## Branches and CI

- `dev` and `prod` are protected by convention (GitHub plan limits make this a rule, not a setting): never push to them directly. Flow is `feat/*` into `dev` by PR, then `dev` into `prod` by PR.
- Every PR runs `.github/workflows/ci.yml` (ruff, pytest, contract check, lint, build). Merge only when green.
- Vercel deploys `dev` as a preview with a stable branch URL and `prod` as production.

## Function limits and cold start

- Runtime: Python 3.12 on Vercel with fluid compute, region `iad1` (same region as Neon US East 1).
- Timeout: no override in the repo; the project default applies. Deep health stays under 5 s by design (4 s per check).
- Latency measured against the `feat/s5-infra` preview (db check failing early, so this is function overhead only): `/api/health` 0.27 to 0.28 s over three samples 20 s apart.

## After a deploy: backfill the dev database

Once the detection engine is merged and `dev` has deployed, fill dev with history without sending alerts:

```bash
curl -X POST "$DEV_API_URL/api/sim/advance" -H 'Content-Type: application/json' \
  -d '{"to": "2026-10-01T00:00:00Z", "deliver": false}'
```

Run the same call against prod when it should open with history in place. `POST /api/sim/reset` returns either database to `sim_start`.

## Live demo order (SPEC 11.4)

Run on dev unless the panel is shown prod. `$API` is the environment's API URL.

1. Reset to a clean start: `POST $API/api/sim/reset`.
2. Dry history up to the week before the incidents: `POST $API/api/sim/advance {"to": "2026-08-06T00:00:00Z", "deliver": false}`. Nothing is sent.
3. Open the Incidents page and show it empty at that date. Check the System page: heartbeats are green and `DELIVERY_MODE` is `live`.
4. Live advance over the week of 2026-08-17: `POST $API/api/sim/advance {"to": "2026-08-23T00:00:00Z", "deliver": true}`. Incidents 1a and 3a open, the diagnosis is made (5 to 8 s per call, template fallback after 10 s), the alerts post to Slack in a thread, and the email copy arrives.
5. Optional, for 2b: `POST $API/api/sim/advance {"to": "2026-09-02T00:00:00Z", "deliver": true}`.
6. Show the trace of each agent call in LangSmith (project `funnel-doctor-<env>`, filter by incident id).
7. Step the time bar back to 2026-08-10: no incidents. Time travel reads, it never writes.

To repeat the demo, go back to step 1. A reset empties the diagnosis cache, so the next run calls the model again.

## Deployment limit (Vercel Hobby)

Hobby caps deployments per day. On 2026-12-10 both projects hit it: new deploys fail with a "Deployment rate limited" status that says to retry in 24 hours, and a deploy rejected this way is not retried. The first rejection was at 16:51 UTC on 2026-12-10, so the earliest retry is about 16:51 UTC on 2026-12-11.

### Fewer deployments

Both Vercel projects have an ignored build step (Settings, Git, Ignored Build Step; set through the project API, so it needs no deploy):

```bash
if [ "$VERCEL_GIT_COMMIT_REF" != "dev" ] && [ "$VERCEL_GIT_COMMIT_REF" != "prod" ]; then exit 0; fi
git diff --quiet HEAD^ HEAD . && exit 0
exit 1
```

Exit 0 skips the build, exit 1 builds. Only `dev` and `prod` build, and only when a commit changed the project's own directory (`api/` or `web/`), so docs-only and other-project commits do not deploy. If `HEAD^` is missing the diff fails and the build runs. Redeploys from the dashboard or `vercel redeploy` are not affected by this setting. Each deploy also counts, so push once per finished piece of work.

### Is the limit over?

1. Look at the latest commit status of `dev`: `gh api repos/itsvitoracacio/funnel-doctor/commits/dev/statuses --jq '.[]|"\(.created_at) \(.context) \(.state) \(.description)"' | head`. "rate limited" means still blocked; "Deployment has completed" means deploys work.
2. Or run `cd api && bunx vercel redeploy <latest-dev-deployment-url> --no-wait` and read the answer. This spends one deployment, so use it once.

### Steps once it lifts

1. The director merges PR #19 (`dev` into `prod`).
2. Wait for both production builds, then check the build id on each environment: `curl -s $API/api/health` returns `version`, which must be the merge commit (prod) or the `dev` head (dev). `/api/health` on `dev` before the check still shows the old commit while it is blocked.
3. Redeploy `dev` if its version is behind the `dev` head: a docs-only commit does not trigger a build.
4. Run the checks again: deep health on both (`env` must differ, 200), the watchdog by hand from the Actions tab, and the prod web URL in a real browser.
5. Backfills already in the databases work with any deployed version. A live demo starts with `POST /api/sim/reset` and the dry history to 2026-08-06 (section above), because dry-run rows count as already sent.

## Backfilling a database from a laptop

The deployed API is not needed to fill a database: run the merged `dev` code locally against the Neon URL, with `DELIVERY_MODE=dry_run` and `deliver=false`, and send one `advance` only. A second `advance` while the first runs deadlocks. A live-agent backfill takes about 20 minutes (stub agent: much faster), so run it in the background.
