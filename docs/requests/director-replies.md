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

## Round 3 results and round 3b

Done and verified: S2's wiring and S5's health fix are merged. S3's live run sent 3 threads of 3 Slack messages and 9 emails with real diagnoses and LangSmith traces. S4's local re-test passes SPEC 11 items 1, 2, 3 and 6. S5 backfilled the dev database (1a=48, 2b=28, 3a=61), running the merged code locally because Vercel stopped deploying.

Blocker: Vercel's Hobby plan rate-limited deployments on both projects ("retry in 24 hours"), so dev and prod keep the code they have. Prod runs `eb501b2` (engine and agent and delivery, without the round 2 wiring). Dev runs `2a6db24`. PR #19 (`dev` to `prod`) stays open until deploys work again, because a deploy rejected by the limit is not retried.

Decisions:

- Fewer deployments from now on. Only `dev` and `prod` deploy; feature branches and docs-only commits do not (S5, below). Every session pushes less: one push per finished piece of work.
- The deployed read side can lag the local code for a day. The demo data lives in the databases, so a backfill run locally with the merged code against the Neon database works with any deployed version.
- Before any live demo run: `POST /api/sim/reset`, then the dry history to 2026-08-06. The dry-run rows from a backfill otherwise count as already sent and suppress the live alerts.
- Dry backfills use `AGENT_MODE=stub` unless a real diagnosis is wanted (a live backfill takes about 20 minutes: run it in the background and never send a second `advance` while the first runs).

### S5

1. Stop wasteful deploys. Set Vercel's ignored build step on both projects (project setting, so it takes effect without a deploy) so that only the `dev` and `prod` branches build, and say how you set it. Record it in `docs/ops.md`.
2. Backfill the prod database the same way you did dev, locally with the merged `dev` code against the prod Neon URL, `deliver=false`, in the background. Vitor has approved it. Prod's deployed code differs from `dev` only in the alert wiring, which the backfill does not send.
3. Record in `docs/ops.md` how to find out when the limit lifts and the exact steps to run once it does: merge PR #19 (the director does that), check `/api/health` on both for the new build, and run the checks again.

### S4

1. Push your committed work (`4f6a625` and the round 3 report) in a PR into `dev`. Then stop your API and web servers.
2. After the deploy limit lifts and `dev` is deployed, take the screenshots on the deployed dev URL and exercise play, advance, acknowledge and resolve on a reset dev database, then report in a request file.

### S3, S1, S2

Nothing. Sessions can close.

## Round 4: after the limit lifts

- Vitor says "merge PR #19"; the director merges it and checks both deploys.
- S5 reruns the health checks; S4 takes the deployed screenshots.
- Vitor runs the live part of the demo on dev (SPEC 11.4); rehearsal against SPEC 11, items 1 to 6; README polish.
