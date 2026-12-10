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

## Round 3: now

State: S2's wiring (PR #16) and S5's health fix (PR #15) are merged into `dev`. The backfill gives 1a=48, 2b=28, 3a=61. Open incidents: none at 2026-07-01 and 2026-08-06; 1a at 08-07; 1a, 1a, 3a at 08-19; plus 2b, 2b at 09-02; six specific in total at 09-30, with no generic ones open. Two generic incidents on 2026-05-19 opened and resolved by 05-26 and stay in the history. Alerts: P1 alone on 08-07 (1a), 08-18 (3a) and 09-01 (2b NA-03); P2 as a batch of one on 08-11, 09-01 and 09-03; the only multi-incident batch is 2026-05-19.

### S3

Review S2's wiring as merged on `dev`. Run one live `advance` on a local database with real Slack and email following SPEC 11.4: dry history to 2026-08-06, then live to 2026-08-23. Expect 1a on 08-07 (alone), 1a contact form on 08-11 (a batch of one) and 3a on 08-18 (alone), plus SLA-breach follow-ups threaded under them. Report what arrived in Slack and email and what LangSmith shows. Vitor has approved the live run. Known limit from S2: an `sla_breach` event is committed before its alert goes out, so a crash between the two skips that alert; accepted.

### S4

Re-test SPEC 11 items 1 to 3 and 6 on a local backfill with the Interceptor Test profile, at 2026-08-05, 08-10, 08-19 and 09-02 (values above). After the second `dev` to `prod` PR deploys, take the screenshots on the deployed dev URL. Report in a request file.

### S5

Run the dev backfill with `deliver=false` once `dev` has deployed PR #16 (`GET /api/health` shows the new build), check 1a=48, 2b=28, 3a=61, then say whether prod should get the same backfill before the demo (default yes, with `deliver=false`). Vitor has approved both backfills. The watchdog email arrived or not is Vitor's check, not yours.

### S1 and S2

Nothing. S2's detection and wiring are done; close both sessions. Reopen S2 only if the live run or the re-test finds a detection bug.

## Round 4: after round 3

- The director opens the second `dev` to `prod` PR, with Vitor's yes.
- Vitor runs the live part of the demo on dev (SPEC 11.4) and checks Slack, the email and LangSmith.
- Rehearsal against SPEC 11, items 1 to 6; README polish.
