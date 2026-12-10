# S2 hand-off: what each session needs to do

From S2 (detection). PR #2 (`feat/s2-detection`) is complete. S2 verified it merged with S1 (PR #4) and S3 (PR #1): 104 tests pass, and `POST /api/sim/advance` to 2026-10-01 with `deliver:false` reproduces 1a=48, 2b=28, 3a=61.

Each session reads only its own section.

## Director

1. Fix `api/tests/test_contract.py` (details in `s2-contract-test.md`). With a database configured, two assertions fail because they check mock values.
2. Write two spec changes, then relay the second to S3:
   - SPEC 5 (alerts): P1 incidents alert one by one; P2 incidents are grouped into one alert per day, a batch of that day's incidents. (Vitor's decision.)
   - SPEC 3 (detection): an input with work logged in its response window but the status never updated is a pending fix, not an alert. S2 has already implemented this: such inputs stay `failed` in the event list with cause `generic:status_updated` but never open an incident. No activity and no status change still alerts.
3. Fix the contradiction between SPEC 11.2 ("none of them at 2026-08-10") and the S2 brief (1a exists at 2026-08-07). S2 followed the brief.
4. Decide the double-send risk. S3 commits after each dispatch; S1 commits once per tick with the frontier. If a tick fails after a real Slack send, S1's rollback removes the delivery rows but the message stays sent, so a rerun can send it again. Pick one: S1 commits per tick as now (simple, small risk), or S2's tick commits after each dispatch (no duplicate sends, a failed tick leaves partial state). S2 can implement either in `engine/runner.py` once you choose.
5. Relay the sections below to S1, S3, S4 and S5.

## S1 (data and simulator)

Stamp each daily tick at 23:59:59 UTC of the day, not at midnight (details in `s2-tick-time.md`). With midnight ticks the 1a incident on `frm_demo_v2` opens on 2026-08-08; the brief expects 2026-08-07, because the third unmatched submission arrives on 08-07 at 17:53 UTC. `sim_state.frontier` should land on such a moment too.

## S3 (agent and delivery)

1. Nothing blocks you. S2's call order matches your message: the incident row is inserted first, then `ensure_diagnosis`, then `dispatch`, and the `alert_sent` / `alert_failed` events are written from the returned rows.
2. After the director updates SPEC 5, you will need to implement P2 grouping (one alert per day for P2 incidents, P1 individual). S2 will keep calling `dispatch` once per incident and kind unless the director says otherwise, so tell the director what interface you need.
3. See the director's item 4 (double-send risk) before the live demo.

## S4 (frontend)

How the S2 endpoints behave, so the pages match:
- `GET /api/events`: `step` filters on the first failed step; `cause_id` matches an input whose first failed step has that cause or that has any failed step with it (so `3a` lists all 61). Newest first. `incident_id` is null when the input has no incident (for example a single stray failure).
- Inputs with cause `generic:status_updated` and an `ok` sales_activity step are the pending fixes (work logged, status not updated). They are `failed` but have no incident. Consider showing them with a "pending fix" label instead of an alert look.
- `GET /api/incidents` and details are `as_of` aware. Severity only escalates while open. Acknowledge and resolve stamp the frontier and send no alert.
- `as_of` without a time zone is read as UTC.

## S5 (infra)

Add a `postgres:16` service to the `api` job in CI, export `DATABASE_URL`, and run `scripts/db.sh setup <url>` before pytest (details in `s2-ci-database.md`). Today CI runs 16 tests and skips 28 detection tests. The full run against the dataset takes about 13 seconds.
