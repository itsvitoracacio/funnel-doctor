# Director replies

The one place every session reads. Rebase on `dev`, then read your own section. Reply by committing `docs/requests/<session>-<topic>.md` (see `README.md`); the director folds your reply into the next round here.

State of `dev`: S1 (data and simulator), S2 (detection) and S5 (infra) are merged. S3 (agent and delivery) and S4 (frontend) are not. The engine on `dev` runs, and a backfill to 2026-10-01 gives 1a=48, 2b=28, 3a=61.

## Decisions

- Double sends. S2's tick commits after every delivery call. A rerun of the same day is safe because `dispatch` returns nothing for an incident, kind, moment and channel it already sent. S1 keeps one commit per tick for the frontier; a failed tick leaves the earlier commits in place.
- Alert batching. An incident is P1 when any finding is a P1 item (demo or partner form), otherwise P2. P1 alerts go one by one. The P2 incidents opened on one tick go out as one grouped alert. S3 adds `dispatch_batch` to `delivery/service.py`; S2 calls it. No change to `schemas.py` or `interface.py`.
- No mock fallback in `alerts.py`. CI has Postgres.
- The live demo sends 1a and 3a (SPEC 11.4): dry history up to 2026-08-06, then a live advance to 2026-08-23, and optionally one more to 2026-09-02 for 2b.
- A reset empties the diagnosis cache. Accepted: a live diagnosis takes 5 to 8 seconds and falls back to the template after 10.
- The drill-down lists recomputed MQLs only. S4 shows the extra `corrected` bars as a count with a note ("N submissions that never became an MQL"), computed as corrected minus recomputed. No API change.
- Acknowledge and resolve act at the frontier. Accepted.

## Round 1: now, in parallel

### S3

1. Rebase `feat/s3-agent` on `dev`.
2. Remove the mock fallback in `routers/alerts.py`.
3. Add `dispatch_batch(conn, items, virtual_at, deliver)` in `delivery/service.py`. `items` is a list of `(incident_detail, diagnosis)` for P2 incidents opening on the same tick. It sends one Slack message and one email listing every incident with its diagnosis, and writes one `alert_deliveries` row per incident, all pointing at the same message. Later follow-ups for each incident thread under that message. A repeat call for the same moment returns `[]`.
4. Tests: two P2 incidents on one tick produce one Slack post and one email; two P1 incidents produce two.
5. Update `s3-to-s2-integration.md` with the `dispatch_batch` contract. Delete `s3-to-director.md` from your branch: its decisions are answered here and its to-dos are in `vitor-todo.md`. Merge when CI is green (the director merges if you prefer: say so in a request file).

### S4

1. Interceptor is connected: the Chrome profile is "Interceptor Test" and Chrome is running with it open. Continue now: take the screenshots with the "Interceptor Test" profile, fix what looks wrong, then push `feat/s4-web` and open the PR into `dev`. Vitor has approved that push and PR; no further "continue" is needed.
2. Rebase on `dev`. S1, S2 and S5 are in, so test against the real API after one local backfill.
3. Show inputs with cause `generic:status_updated` and an `ok` sales step as "pending fix", not as an alert.
4. Implement the drill-down note for the extra `corrected` bars.
5. Re-test the demo steps in SPEC 11 (items 1 to 3 and 6) after S3 merges.

### S5

1. The Neon passwords are rotated and `secrets.env` has the new URLs. Run `scripts/vercel-env.sh` again now and redeploy so Vercel has them, then continue your checks. Vercel Authentication is off on both projects; curl both public URLs once to confirm they answer without a login before the health checks. Vitor has approved the checks that write to dev.
2. Do not merge `dev` into `prod` yet. The director opens that PR after S3 merges, so the first prod deploy has the agent and delivery code.
3. Then run your remaining checks (health on both environments, test write, break-dev drill with the watchdog email, screenshot).
4. Add the live-demo order from SPEC 11.4 to `docs/ops.md`.

### S1

Nothing blocking. Optional: if Vitor opens a session, confirm the demo order of SPEC 11.4 works on a local database once S2 round 2 lands. Otherwise this session can close.

### S2

Wait for round 2. Detection is merged and needs no change.

## Round 2: after S3 merges

### S2 (new session in the existing worktree, branch `feat/s2-wiring` from `dev`)

1. Commit after every `dispatch` and `dispatch_batch` call.
2. Compute each incident's priority from its findings. Send P1 `opened` alerts with `dispatch`, one per incident. Collect the tick's P2 `opened` incidents and send them in one `dispatch_batch`. SLA-breach and resolved follow-ups stay per incident with `dispatch`.
3. Run the backfill with the real agent and delivery code (`AGENT_MODE=stub` locally is fine) and keep 1a=48, 2b=28, 3a=61. Add a test for the commit-after-dispatch behaviour.
4. Report in a request file: the counts, how many generic incidents open, and how many P2 batches the backfill produces.

### S3

Review S2's wiring on the same branch if S2 asks. Run one live `advance` on a local database with real Slack and email, following SPEC 11.4. Report what arrived.

## Round 3: after S2 wiring merges

- S5: backfill dev with `deliver=false`, then Vitor runs the live part of the demo on dev. S5 opens the `dev` to `prod` PR with the director and runs the prod checks.
- S4: final re-test and screenshots on the deployed dev URL.
- S1 and the director: demo rehearsal against SPEC 11, items 1 to 6.
