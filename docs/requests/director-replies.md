# Director replies

The one place every session reads. Update from `dev`, then read your own section. Merged branches are done; new work goes on a new branch from `dev`. Reply by committing `docs/requests/<session>-<topic>.md` (see `README.md`); the director folds your reply into the next round here.

State of `dev`: S1 (data and simulator), S2 (detection), S3 (agent and delivery), S4 (frontend) and S5 (infra, round 1) are merged. The engine on `dev` runs, and a backfill to 2026-10-01 gives 1a=48, 2b=28, 3a=61.

## Decisions

- Double sends. S2's tick commits after every delivery call. A rerun of the same day is safe because `dispatch` returns nothing for an incident, kind, moment and channel it already sent. S1 keeps one commit per tick for the frontier; a failed tick leaves the earlier commits in place.
- Alert batching. An incident is P1 when any finding is a P1 item (demo or partner form), otherwise P2. P1 alerts go one by one. The P2 incidents opened on one tick go out as one grouped alert. S3 adds `dispatch_batch` to `delivery/service.py`; S2 calls it. No change to `schemas.py` or `interface.py`.
- No mock fallback in `alerts.py`. CI has Postgres.
- The live demo sends 1a and 3a (SPEC 11.4): dry history up to 2026-08-06, then a live advance to 2026-08-23, and optionally one more to 2026-09-02 for 2b.
- A reset empties the diagnosis cache. Accepted: a live diagnosis takes 5 to 8 seconds and falls back to the template after 10.
- The drill-down lists recomputed MQLs only. S4 shows the extra `corrected` bars as a count with a note ("N submissions that never became an MQL"), computed as corrected minus recomputed. No API change.
- Acknowledge and resolve act at the frontier. Accepted.

- The generic rule opens at 15 findings in 7 days (S2's choice, from the data). It leaves two generic incidents in the history (2026-05-19) and none open from 2026-07 on.
- `bun run dev` showing a blank page on a hard load of `/` is low priority: the demo runs the production build on Vercel. S4 looks only if it takes under 15 minutes.
- S3's branch has a merge of an older `dev`, so history is not linear. Accepted; no force-push anywhere.

## Round 4: local acceptance first, one deploy per host after

State: S1 to S5 work is merged into `dev` (PR #21 and #22 included), the dev and prod databases are backfilled, and Vercel's deploy limit blocks both projects for up to 24 hours. The ignored build step already keeps feature branches and docs commits from deploying.

Decisions:

- Feature freeze. Nothing merges into `dev` except fixes found by the acceptance run below.
- Everything is tested locally first, against a local database, with the production builds (`uvicorn` for the API, `next build` plus `next start` for the web). Only after Vitor approves the acceptance report does anything deploy.
- Each host gets one deploy for the demo, plus at most one for a fix. Auto-deploy on push is off on every new host; deploys are started by hand from `prod`.
- Hosts, in order of preference: Vercel if its limit has lifted by then (nothing to change); otherwise the API on Render (free) and the web app on Netlify (free, 15 credits per production deploy), or Vercel Pro for a month if both fail. Vitor creates the accounts only when the acceptance report passes.

### S4: acceptance run

On a local database at `dev` HEAD, with the Interceptor Test profile, run SPEC 11 items 1 to 6 end to end through the UI, including play, advance, acknowledge and resolve, and the live-demo order from `docs/ops.md` (reset, dry history to 2026-08-06, live advance to 2026-08-23) with `DELIVERY_MODE=dry_run` and `AGENT_MODE=stub`. Report a pass or fail per item, with pixel captures, in `docs/requests/s4-acceptance-report.md`. Fix UI defects found, in a PR into `dev`.

### S4: answers to your report

- Item 4: yes, run the live advance to 2026-08-23. Start the API with the Slack and Resend variables unset so it cannot send, and keep `DELIVERY_MODE=dry_run`. Check that the dry_run rows match the plan: 1a on 08-07, the 1a contact form on 08-11, 3a on 08-18, plus the SLA-breach follow-ups.
- Item 5 is covered: S3's live run (PR #17) showed a LangSmith run per incident, tagged with its incident id.
- Push the commit on a new branch and open the PR into `dev`: approved. Also collapse runs of identical consecutive timeline entries on the incident page (for example "updated x30") so a resolved incident's timeline is readable.
- Stop your API and web servers when you are done, and tell S5's Chrome tab group apart from yours: use only your own tab group.
- S5's PR #24 is merged into `dev`; rebase before you push.

### S5: deploy runbook, rehearsed locally

Write `docs/deploy-runbook.md` with, for the Render API and the Netlify web app: the exact settings (build command, start command, root directories, Python version, env vars by name, health check path, auto-deploy off), the order of steps, and a rollback. Rehearse every command locally: start the API with the exact start command against the dev database, build and start the web app with `NEXT_PUBLIC_API_URL` pointing at it, and confirm they work together. Add a keep-alive step (the watchdog already hits `/api/health/deep` every 5 minutes; say whether that is enough to stop Render's 15-minute sleep and what to add if not). Check Netlify's support for this Next.js version from its documentation. List what Vitor must click, as numbered steps. Open a PR into `dev`.

### S3, S1, S2

Nothing. Close the sessions.

## Round 5: after Vitor approves the acceptance report

- Vitor creates the Render and Netlify accounts (or confirms Vercel's limit lifted), following the runbook's steps.
- S5 runs the runbook; the director merges PR #19 first if Vercel is the host.
- S5 and S4 rerun health checks and screenshots on the deployed URLs. Vitor runs the live demo once, then rehearses.
