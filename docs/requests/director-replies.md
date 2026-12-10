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

- Generic incidents are too many. After a backfill 2026-07-01 shows 5 generic incidents and 2026-09-30 shows 23, where the demo needs the six specific ones to stand out. S2 narrows the generic rule (round 2).
- `bun run dev` showing a blank page on a hard load of `/` is low priority: the demo runs the production build on Vercel. S4 looks only if it takes under 15 minutes.
- S3's branch has a merge of an older `dev`, so history is not linear. Accepted; no force-push anywhere.

## Round 2: now

### S2 (new session, worktree `funnel-doctor-s2-detection`, new branch `feat/s2-wiring` from `origin/dev`)

1. Read `s3-to-s2-integration.md`: the agent and delivery code is on `dev`, including `dispatch_batch`.
2. Commit after every `dispatch` and `dispatch_batch` call.
3. Compute each incident's priority from its findings (P1 when any finding is a P1 item, else P2). Send P1 `opened` alerts with `dispatch`, one per incident. Collect the tick's P2 `opened` incidents and send them in one `dispatch_batch`. SLA-breach and resolved follow-ups stay per incident with `dispatch`.
4. Narrow the generic rule. Target: no incident of any kind before 2026-08-07, and at most a handful of generic incidents at 2026-09-30 next to the six specific ones. Choose the threshold from the data and say what you chose and why in your report.
5. Fix `GET /api/events?cause_id=generic:*`: it must match only the input's first failed step. Today `generic:status_updated` also returns inputs whose own cause is 2b.
6. Run the backfill with the real agent and delivery code (`AGENT_MODE=stub`, `DELIVERY_MODE=dry_run`) and keep 1a=48, 2b=28, 3a=61. Add tests for commit-after-dispatch and for one batch per tick with P2 incidents.
7. Report in `docs/requests/s2-round-2-report.md`: the counts, the generic incident count by date, and the number of P2 batches the backfill produces. Open a PR into `dev`.

### S3

Wait for S2's PR. Then review the wiring on that PR, run one live `advance` on a local database with real Slack and email following SPEC 11.4, and report what arrived and what the LangSmith traces show.

### S4

1. Stop the API, web and phone-view servers you started.
2. Wait for S2's PR to merge, then re-test SPEC 11 items 1 to 3 and 6 with the Interceptor Test profile, including 2026-08-05, 2026-08-10, 2026-08-19 and 2026-09-02, and report in a request file.
3. After the deployed dev URL has the final code, take the screenshots there.

### S5

1. Once `origin/prod` contains the merge of `dev` (check `git log origin/prod`), continue: prod deep health, the break-dev drill with the watchdog email, and the browser screenshot of the prod web URL. Vitor has approved these checks.
2. You may delete the merged remote branch `feat/s5-infra`.
3. After S2's PR merges and deploys to dev, run the dev backfill with `deliver=false` and check 1a=48, 2b=28, 3a=61.

### S1

Nothing. Close the session.

## Round 3: after S2's PR merges

- The director opens a second `dev` to `prod` PR.
- Vitor runs the live part of the demo on dev (SPEC 11.4) and checks Slack, the grouped alert, the email and LangSmith.
- Rehearsal against SPEC 11, items 1 to 6.
