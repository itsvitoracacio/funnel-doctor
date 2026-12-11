# Deploy runbook: Render (API) and Netlify (web)

Plan B for when Vercel's deploy limit blocks us (see `docs/ops.md`, "Deployment limit"). Plan A is Vercel: if its limit has lifted, merge PR #19 and follow "Steps once it lifts" in `ops.md` instead. Nothing here changes the code: the API and the web app are the same as on Vercel, only the hosts differ.

Every command below was rehearsed on this machine from a clean export of `dev`, against the dev Neon database. What could not be rehearsed is marked "not rehearsed".

## What runs where

| | Host | Plan | Source |
|---|---|---|---|
| API | Render web service | Free | branch `prod`, root directory `api` |
| Web | Netlify site | Free | branch `prod`, base directory `web` |
| Database | Neon `funnel-doctor-prod` | unchanged | `NEON_PROD_URL` |

The browser calls the API directly, so the web build needs the API URL and the API needs the web URL (CORS). The web URL is fixed first by choosing the Netlify site name, so neither side waits on the other.

## Settings: Render API

| Setting | Value |
|---|---|
| Type | Web Service, runtime Python |
| Branch | `prod` |
| Root directory | `api` |
| Region | a US East region (Neon is in AWS US East 1) |
| Build command | `pip install uv && uv sync --frozen --no-dev` |
| Start command | `uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |
| Auto-Deploy | Off (the service's Settings page, Auto-Deploy: Off; deploys are started by hand) |
| Instance type | Free |

The shallow `/api/health` is the Render health check on purpose: it touches nothing outside the process, so an outage of Neon, Slack or OpenAI never restarts the service. The deep check stays with the watchdog.

Environment variables (names; values come from `~/.config/funnel-doctor/secrets.env`, and `scripts/vercel-env.sh` shows the prod values):

| Name | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.16` (rehearsed version; Render needs the full version in this variable) |
| `APP_ENV` | `prod` |
| `DATABASE_URL` | the value of `NEON_PROD_URL` (the pooled string) |
| `AGENT_MODE` | `live` |
| `DELIVERY_MODE` | `live` |
| `WEB_ORIGINS` | the Netlify URL, for example `https://funnel-doctor.netlify.app` (no trailing slash; comma-separate more than one) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | key; `gpt-4.1-mini` |
| `LANGSMITH_API_KEY`, `LANGSMITH_TRACING`, `LANGSMITH_PROJECT` | key; `true`; `funnel-doctor-prod` |
| `SLACK_BOT_TOKEN`, `SLACK_ALERT_CHANNEL` | token; `#funnel-doctor-alerts` |
| `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | key; `Funnel Doctor <onboarding@resend.dev>`; the owner's address |

`PORT` is set by Render (default 10000); the start command reads it. The build version in `/api/health` comes from Render's `RENDER_GIT_COMMIT`, which the API reads since PR #24.

## Settings: Netlify web

| Setting | Value |
|---|---|
| Site name | the name chosen in step 1 of the click list |
| Branch to deploy | `prod` |
| Base directory | `web` |
| Build command | `bun install --frozen-lockfile && bun run build` |
| Publish directory | leave the default; Netlify's Next.js adapter sets it |
| Build status | Stopped (Project configuration, Build & deploy, Continuous deployment, Stop builds); deploys are started by hand |

Environment variables:

| Name | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | the Render service URL, for example `https://funnel-doctor-api.onrender.com`, no trailing slash |
| `NODE_VERSION` | `22` (not rehearsed: the rehearsal build ran on Node 26) |

`NEXT_PUBLIC_API_URL` is baked into the JavaScript at build time (the rehearsal bundle contained the URL). Set it before the first build; changing it later needs a new build.

Why Netlify can run this app, from its documentation: it runs Next.js through the OpenNext adapter, which supports every Next.js version from 13.5, and its compatibility table lists Turbopack and Cache Components as fully supported. This app is on Next.js 16.5.1 and uses both (`cacheComponents` in `next.config.ts`). The docs were read in this session; no Netlify build has been run. Bun: Netlify detects Bun only from a `bun.lockb` file and this repo has the text lockfile `bun.lock`, so the build command installs explicitly. Netlify's docs say builds use the Bun version pre-installed in its build image.

## Order of steps

1. Netlify: create the site with the chosen name, set the two env vars (with a placeholder API URL if Render is not up yet), and stop builds. No build runs yet.
2. Render: create the service with the settings above, `WEB_ORIGINS` set to `https://<site-name>.netlify.app`, auto-deploy off. Create it, then use Manual Deploy for the first deploy of `prod`.
3. Check the API: `curl -s https://<render-url>/api/health` returns `env:"prod"` and a 7-character version equal to the `prod` head. The first request after a deploy can take up to a minute.
4. Check the API in depth: `curl -s -X POST "https://<render-url>/api/health/deep?source=manual"` returns 200 with `db`, `slack`, `openai` ok. Then `curl -s https://<render-url>/api/incidents | jq length` returns 8 (the prod database is backfilled).
5. Netlify: set `NEXT_PUBLIC_API_URL` to the real Render URL if it was a placeholder, then Trigger deploy (production). One deploy costs credits, so do not trigger it twice without a reason.
6. Check the web app in a real browser (Interceptor): `https://<site-name>.netlify.app/incidents` lists 6 open incidents with the oracle counts. If the page loads but is empty, open the browser console: a CORS error means `WEB_ORIGINS` on Render does not match the site URL exactly.
7. Point the watchdog at the new API: set the repository variable `PROD_API_URL` to the Render URL (`gh variable set PROD_API_URL --body https://<render-url>`), then run the watchdog by hand from the Actions tab.
8. Run the live demo order from `docs/ops.md` against the Render API, after the dry history reset.

## Keep-alive

Render's free web service spins down after 15 minutes without inbound traffic, and spinning up takes about a minute (Render docs). The watchdog calls `/api/health/deep` on prod every 5 minutes, which is inbound traffic three times inside each 15-minute window, so while it runs on time the service stays awake.

It is not a guarantee: GitHub's scheduled workflows are best effort. GitHub says they can be delayed, most at the start of every hour (this workflow's `*/5` fires at minute 0), and that queued jobs may be dropped under high load. In a public repository GitHub also disables scheduled workflows after 60 days without repository activity.

Free instance hours: 750 a month per workspace, while a service is running. A month has up to 744 hours (31 days), so one always-awake service fits with 6 hours to spare and nothing else free can run beside it.

Before the demo and the rehearsal:

- Open `https://<render-url>/api/health` two minutes before starting, so no cold start lands in front of the panel.
- If the watchdog's cadence matters more, move it off minute 0 by changing the cron to `2-59/5 * * * *` (a one-line change in `.github/workflows/watchdog.yml`, needs a PR).
- Optional: an external uptime pinger on `/api/health` every 10 minutes. No service was tried here.

## Rollback

- API: Render, the service, Deploys, pick a recent successful deploy, Rollback, then Rollback to this deploy. Render starts a new deploy that reuses the earlier build artifact, so it is much faster than a build. A rollback from the dashboard also turns auto-deploy off, which is already our setting.
- Web: Netlify, Deploys, open the last good deploy, Publish deploy. It is instant and does not start a build. With auto publishing off, no later Git push overwrites it.
- Database: nothing to roll back. `scripts/db.sh reset-state <url>` empties the derived tables, and the simulator can backfill again (`docs/ops.md`, "Backfilling a database from a laptop").
- Back to Vercel: set `PROD_API_URL` back, merge PR #19 after the limit lifts, and follow `ops.md`.

## Vercel freeze switch

While frozen, no Vercel build starts for any branch, `dev` and `prod` included. It is the project's ignored build step, set to `exit 0`, one setting per project, changed through the API (no push, no deploy):

```bash
scripts/deploy-freeze.sh status    # reads both projects back from the API
scripts/deploy-freeze.sh freeze    # now: nothing builds
scripts/deploy-freeze.sh open      # deploy day: dev and prod always build
scripts/deploy-freeze.sh normal    # afterwards: dev and prod build only when their own folder changed
```

Every call reads the setting back and exits non-zero if the API does not hold what was asked for. Skipped builds create no deployment and do not count against the deployment limit. The single deploy is in `docs/deploy-day.md`.

## What Vitor must click

1. Pick a Netlify site name (for example `funnel-doctor`) and check that `https://<name>.netlify.app` is free.
2. Create a Netlify account, then Add new project, Import an existing project, GitHub, repository `funnel-doctor`. Branch `prod`, base directory `web`, the build command above.
3. Netlify, Project configuration, Environment variables: add `NEXT_PUBLIC_API_URL` and `NODE_VERSION` from the table.
4. Netlify, Project configuration, Build & deploy, Continuous deployment: Stop builds.
5. Create a Render account, then New, Web Service, connect the GitHub repository. Branch `prod`, root directory `api`, runtime Python, the build and start commands above, instance type Free, a US East region.
6. Render, the service, Environment: add every variable in the table (paste the values from `~/.config/funnel-doctor/secrets.env`; never into chat).
7. Render, the service's Settings: Health Check Path `/api/health`, Auto-Deploy Off. Then Manual Deploy, Deploy latest commit of `prod`.
8. Tell the S5 session the two URLs. It runs steps 3 to 7 of "Order of steps" and reports.
9. After approving the result: Netlify, Trigger deploy, once.
