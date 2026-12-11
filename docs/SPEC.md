# Funnel Doctor: spec

Funnel Doctor watches the MQL pipeline of a B2B company (Quillon Labs, invented data), checks that every input that should become a worked MQL actually moves through every step, explains why when it doesn't, and raises an alert with the cause, the fix and an SLA. It is a take-home for the Marketing Technology Engineer role at TRM Labs. It deals with the three most valuable root causes found in `eda/`:

| Cause | What broke | Step | Items | Value at stake |
|---|---|---|---|---|
| 1a | v2 demo and contact forms (new IDs after the CMS migration) never create an MQL | mql_created | 48 | $1.23M |
| 2b | Routing table not updated after the FY27 territory change; MQLs go to ADs who left | routed | 28 | $0.96M |
| 3a | #mql-emea was archived; every alert to it fails (`channel_not_found`) | notified | 61 | $2.08M |

Everything else that fails is caught by a generic fallback (rule per step, diagnosed by the agent). The numbers above are the regression oracle: the detection rules must reproduce the item counts (`app/constants.py: ORACLE_CAUSE_COUNTS`, `rc.flag_long` in the dev database).

## 1. The pipeline: six steps per input

An input is a form submission or a list-import MQL. The system checks every input at every step.

| # | Step (`Step`) | Expected | Fails when | Source tables |
|---|---|---|---|---|
| 1 | `capture` | The submission or import is recorded | never fails in this dataset | form_submissions, mql_events |
| 2 | `mql_created` | A qualifying submission creates an `mql_events` row at the same timestamp | no row for the submission | form_submissions, mql_events |
| 3 | `routed` | A `routing_log` row assigns an AD who is active and is the account's AD as of that time | owner inactive as of the MQL date, or equals the `old_ad` of a territory change already in force; `SYS-QUEUE` is a weaker failure (no account) | routing_log, team, territory_changes, accounts |
| 4 | `notified` | A `notifications_log` row exists and `delivered = true` | `delivered = false`, or no row (list imports) | notifications_log |
| 5 | `sales_activity` | An AD logs activity on the MQL's own contact within the response window, or the status moved | neither happened by `window_end` | ad_activity, mql_status_history |
| 6 | `status_updated` | The status moves off `MQL` within the response window (this is "worked", as the weekly report counts it) | still `MQL` at `window_end` | mql_status_history |

- Response window: P1 (demo, partner forms) = 24 hours; P2 (everything else, all imports) = 5 weekdays Mon-Fri, same time of day, a weekend start counts as Monday 00:00. Port of `rc.add_bdays` in `db/root_causes.sql`.
- A step is `pending` while its window is still open at `as_of`. A pending step is never a failure.
- A step is `skipped` only when its input does not exist (no MQL, so nothing can be routed). Otherwise every step is evaluated independently.
- `failed_step` = the first failed step in order. The item's `cause_id` and incident come from it.
- Two table columns, computed from the steps (`EventSummary.health` and `.outcome`):
  - Health: `failed` when capture, mql_created, routed, notified or sales_activity failed (or an added check failed); otherwise `healthy`.
  - Outcome: `worked` (status moved off MQL within the window), `unworked` (it did not, or the input never became an MQL), `within_window` (still open), `excluded` (an input that was expected not to become an MQL: a free-mail submission after the date free-mail contacts stopped creating MQLs, derived from the data as of `as_of`; it is healthy and is not counted as unworked).
- The legacy three-way `verdict` stays in the API (`failed`, `in_progress`, `healthy`) for the activity chart.

## 2. Time: a virtual clock and a frontier

- The data covers 2026-04-01 to 2026-09-30 (UTC). `sim_state` holds `sim_start`, `sim_end`, `frontier`, `tick_seconds` (86400: one daily check).
- Every read endpoint takes `as_of` (default: the frontier). The system must show exactly what it would have known at that moment. See `api/app/asof.py` for the traps: several columns in the source describe *today* (`status_today`, `current_owner`, `accounts.ad_owner`, `team.active`).
- Time travel is a filter. Derived state (incidents, findings, deliveries) carries virtual timestamps; reading at an earlier `as_of` just hides what had not happened yet. Moving `as_of` back deletes nothing. Moving the frontier back does: see `POST /api/sim/rewind`.
- Advancing is the only thing that writes. `POST /api/sim/advance {to, deliver}` runs one tick per day from the frontier to `to`, each stamped 23:59:59 UTC of that day (so a rule that fires on day D is visible at any `as_of` on D after that moment); each tick evaluates the rules as of that day, opens/updates/resolves incidents, asks the agent for a diagnosis, and sends alerts (Slack and email) when `deliver` is true. Idempotent: ticking a day twice changes nothing. Alerts are sent only the first time the frontier passes a moment.
- A backfill from `sim_start` to `sim_end` runs with `deliver=false`, so the demo can start with history in place without spamming Slack. During the presentation, advance with `deliver=true` to show the real alerts arrive.
- `POST /api/sim/reset` empties the derived tables and moves the frontier back to `sim_start`.
- `POST /api/sim/rewind {to}` moves the frontier back to day `to` (end of that day) and erases everything derived after it: findings, incidents opened after it, deliveries, diagnoses, proposals, watchlist items, opportunities rows and timeline events. Incidents resolved after `to` reopen and lose `resolved_at`, `resolved_by` and `monitoring_until`. Advancing again re-runs those days and sends the alerts again. It works in every environment, and it refuses a `to` at or after the frontier. After a rewind the UI sets `as_of` to the frontier when `as_of` was later than it.

## 3. Detection

### Rules

A rule is a pure function `evaluate(conn, as_of) -> list[Finding]` (`app/engine/types.py`). Same data and same `as_of` give the same findings. No LLM is involved in detection.

| Rule | cause_id | step | Finding (one per item) | entity_key (defines the incident) |
|---|---|---|---|---|
| R-1a | `1a` | mql_created | a submission with no MQL on a form that created no MQL in the trailing 14 days and has 3+ unmatched submissions (a form outage). `found_at` = submission time + 15 min | `form_id` |
| R-2b | `2b` | routed | an MQL assigned to the `old_ad` of a territory change whose `effective_date` is on or before the MQL date (the EDA definition). Evidence includes `team.active/end_date` of that AD. `found_at` = `assigned_at` | the old AD's `user_id` |
| R-3a | `3a` | notified | a `notifications_log` row with `delivered = false`. `found_at` = `sent_at` | `channel` |
| generic | `generic:<step>` | any | any item whose step failed and that no specific rule claimed (partial form failures such as the free-mail newsletter submissions, customer accounts, no activity, status not updated, import with no alert, SYS-QUEUE routing) | `routed:<reason>` for routing, the step alone for the other steps |

Work logged inside the response window with the status never updated is a pending fix (cause 5), not an alert: the weekly `corrected` series counts it as worked, and no incident opens for it. An item with no activity and no status change still alerts.

The generic rule covers only the steps that break the system (capture, mql_created, routed, notified); failures at sales_activity and status_updated never open or join a generic incident, and those inputs stay `unworked` in Monitor and the counts. It opens an incident only at 15+ findings for the same entity within 28 days (`GENERIC_MIN_FINDINGS` in `engine/runner.py`), so a single stray failure does not page anyone. Specific rules open on the first finding.

### Incidents

- Incidents group by root cause: 1a by the changelog change (one incident for both v2 forms), 2b by the territory change (one incident for all its old ADs), 3a by channel, generic by step and failure reason (not by form). Findings of the same key attach to the existing incident at any rate; the 15-findings rule applies only to opening, and its window is 28 days. A finding that arrives after a person resolved the incident opens a `prevention_breach` incident linked to it.
- One incident per `(cause_id, entity_key)` episode. Findings attach to it (`incident_findings`); count and value at any `as_of` = findings with `found_at <= as_of`.
- Incident ids are `INC-001` to `INC-999`, a single sequence in order of opening (prevention breaches included). Cause and entity are separate fields.
- `opened_at` = the tick at which the first finding was seen. Status is derived from timestamps, never stored: after `resolved_at <= as_of` it is `monitoring` until `monitoring_until` and `archived` after it (or plain `resolved` when no prevention check is live); else `acknowledged` if `acknowledged_at <= as_of`; else `open`. `acknowledged_by` and `resolved_by` hold the name typed in the browser.
- Only a person resolves an incident: manual `acknowledge` and `resolve` set the timestamp to the frontier. There is no auto-resolve, so one cause keeps one incident for as long as it lasts. After a manual resolve, the first new finding of the same group during the 30 days of monitoring opens a `prevention_breach` incident and alerts at once, with no minimum count.
- Severity and SLA (`app/sla.py`), by value and priority only, never by cause: critical = value at stake of $500k or more; high = any P1 item (a demo or partner submission, including one that never became an MQL) or $250k or more; medium = everything else. SLA hours are virtual: critical acknowledge in 4h / resolve in 24h, high 24h / 72h, medium 72h / 168h, counted from `opened_at`. Severity only goes up while an incident is open and the SLA follows it. The first tick after a due time passes records an `sla_breach` event stamped with the due time and sends one `sla_breach` alert.
- Value at stake = `VALUE_PER_LEAD_USD` ($34,166) per finding whose account is tier A, B or C; $0 otherwise (the Prioritization tab of the EDA).
- Timeline events (`incident_events`): `detected`, `diagnosed`, `alert_sent`, `alert_failed`, `acknowledged`, `sla_breach`, `updated`, `resolved`, `proposal`, `prevention_applied`, `fix_confirmed`, `monitoring_day`, `prevention_breach`.

## 4. The agent (LangGraph, LangChain, OpenAI, traced in LangSmith)

Interface: `app/agent/interface.py`. Detection builds an `EvidenceBundle` (incident facts, sample items, the lookups already made, nearby changelog entries). The agent turns it into:

1. Diagnosis: `reason`, `root_cause`, `probable_solution`, `confidence`. It may run extra read-only lookups (a fixed toolset over `team`, `territory_changes`, `marketing_ops_changelog`, `notifications_log`, `form_submissions`); it never writes and never sees data after `as_of`.
2. Alert message for Slack (blocks) and email (text and HTML): issue, reason, root cause, probable solution, the SLA, affected count and value.

Rules of the road:

- Every LLM call is traced to LangSmith with tags `incident_id`, `cause_id`, `env`, project `funnel-doctor-<env>`.
- Diagnoses are cached in `diagnoses` by `context_hash`; same evidence, no new call. `AGENT_MODE=cache_only` makes the demo run offline. `AGENT_MODE=stub` uses canned text (tests, no key).
- Any LLM failure or timeout falls back to the template diagnosis (`source='template'`). The pipeline never blocks on the model.
- Code computes the SLA, the severity and the value. The model never does.
- Persistence lives in `app/agent/service.py`, called by the engine.

## 5. Delivery

- Alerts (`app/delivery/`): Slack via bot token (`chat.postMessage`, follow-ups threaded under the first message with `thread_ts`) and email via Resend. Every attempt, including failures, is a row in `alert_deliveries`. If Slack fails, the email still goes out and the failure is recorded.
- Batching: an incident is P1 when any of its findings is a P1 item (demo or partner form), otherwise P2. P1 incidents alert one by one, as they open. P2 incidents opened on the same tick are grouped into one alert per day, listing each incident with its own diagnosis. Follow-ups (SLA breach, resolution) stay per incident, threaded under that incident's first message. A follow-up never repeats the first message. It is one or two lines that say what changed since the last message of that incident: that it is still open and for how long, the new finding count, the SLA that just passed, or the breach of a fix.
- System health is separate: a watchdog (scheduled GitHub Actions workflow, outside Vercel) calls `POST /api/health/deep` every 5 minutes. That endpoint checks the database, Slack `auth.test`, OpenAI and LangSmith reachability, and writes a `heartbeats` row. If the call fails, times out or reports `ok:false`, the workflow emails the owner through Resend directly. It does not depend on the app or on Slack. The System page shows the recent heartbeats.
- `DELIVERY_MODE=dry_run` (default) records `dry_run` rows and sends nothing.

## 6. Weekly report and its verification

`GET /api/weekly?as_of=` returns three series per Monday-start week:

| Series | created | worked |
|---|---|---|
| `reported` | `weekly_report.csv` as the team runs it; null until the week has ended | same |
| `recomputed` | MQLs with `mql_timestamp` in the week and `<= as_of` | MQLs whose status moved off `MQL` at or before `min(window_end, as_of)`; business-day windows |
| `corrected` | recomputed + submissions on v2 forms that never became an MQL (cause 1a, by submission week) | recomputed + MQLs with seller activity on their own contact in the window but no status change (cause 5, by MQL week) |

- A week is `window_open` while any of its MQLs is still inside its response window at `as_of`; its worked count can still rise.
- Verification (`/api/weekly/verify`): reported vs recomputed per week and metric, with the difference. The business-day rule reproduces the report in 27 of 27 weeks, so any diff is a bug in one of the two sides. `/api/weekly/{week}/mqls?series=` returns the MQL rows behind a bar so a person can check it by hand, and `definitions` in the response carries the plain-language rule and the SQL for each series.
- Expected corrected numbers (from the EDA, used as test oracle): created 28 -> 38 and worked 3 -> 4 for the week of 2026-08-17.

## 7. API

The contract is `api/app/schemas.py` (Pydantic), published as `docs/openapi.json` by `scripts/export_openapi.sh`. The web app generates `web/lib/api-types.ts` from it (`bun run gen:api`). CI fails if either file is out of date.

| Endpoint | Owner |
|---|---|
| `GET /api/sim`, `POST /api/sim/advance`, `POST /api/sim/reset` | S1 |
| `GET /api/weekly`, `/api/weekly/verify`, `/api/weekly/{week}/mqls` | S1 |
| `GET /api/events`, `/api/events/{item_id}` | S2 |
| `GET /api/incidents`, `/api/incidents/{id}`, `POST .../acknowledge`, `.../resolve` | S2 |
| `GET /api/alerts` | S3 |
| `GET /api/health`, `POST /api/health/deep`, `GET /api/health/heartbeats` | S5 |

Until an owner replaces a router's body, it serves realistic mock data (`app/mock.py`), including time-aware filtering, so the web app can be built against it from the start.

## 8. Environments and branches

| | local | dev | prod |
|---|---|---|---|
| Git branch | `feat/*` | `dev` | `prod` |
| Database | local Postgres per session | Neon project `funnel-doctor-dev` | Neon project `funnel-doctor-prod` |
| Vercel | n/a | preview deployments of `dev` | production deployments of `prod` |
| `APP_ENV` / LangSmith project | `local` / `funnel-doctor-local` | `dev` / `funnel-doctor-dev` | `prod` / `funnel-doctor-prod` |

Flow: `feat/*` -> PR into `dev` -> PR `dev` -> `prod`. Conventional Commits. Never push to `dev` or `prod` directly.

## 9. UI (shadcn/ui, minimalist)

White background, monospace font, few dividers, no decorative color. Importance is carried by font size and weight; state by a glyph and text, not hue. Pages: Monitor (inputs list with the six steps per row), Event detail (step breakdown with reasons and lookups), Incidents (list and detail with diagnosis, SLA, deliveries, timeline), Weekly (chart, verification, drill-down), System (heartbeats, simulation controls). A global time-travel bar (week stepper, slider, date field, "advance") sets `as_of` in the URL.

## 10. Ownership

Each file has one owner. Sessions touch only their own. Need a change elsewhere: write `docs/requests/<session>-<topic>.md` and tell Vitor to relay it to the director session.

| Session | Owns |
|---|---|
| S1 Data and simulator | `api/migrations/`, `api/app/db.py`, `api/app/asof.py`, `api/app/data/`, `api/app/sim/`, `routers/sim.py`, `routers/weekly.py`, `scripts/db.sh` |
| S2 Detection | `api/app/pipeline/`, `api/app/engine/` (except `types.py`), `routers/events.py`, `routers/incidents.py` |
| S3 Agent and delivery | `api/app/agent/` (except `interface.py`), `api/app/delivery/` (except `interface.py`), `routers/alerts.py` |
| S4 Frontend | `web/` |
| S5 Infra | `.github/`, `vercel.json` files, `routers/health.py`, `docs/ops.md`, `scripts/` (except `db.sh`, `export_openapi.sh`) |
| Director | `docs/SPEC.md`, `api/app/schemas.py`, `api/app/constants.py`, `api/app/sla.py`, `api/app/*/interface.py`, `api/app/engine/types.py`, `api/app/mock.py`, root `CLAUDE.md` |

## 11. The demo is done when

1. Backfilled to 2026-09-30, the Incidents page shows 1a (two forms), 2b and 3a with the item counts of the oracle table.
2. Stepping the time bar back to 2026-08-05 shows none of them; at 2026-08-10 shows 1a only (opened 2026-08-07); at 2026-08-19 shows 1a and 3a (3a opened 2026-08-18); at 2026-09-02 shows all three (2b opened 2026-09-01).
3. Clicking any input shows its six steps and, for a failure, the reason with the lookups behind it.
4. After a dry history up to 2026-08-06, a live `advance` to 2026-08-23 posts the real alerts to Slack and emails the fallback copy: 1a (opened 08-07 and 08-11) and 3a (opened 08-18), each in a thread, with the P2 incidents of a day grouped in one alert. A further live advance to 2026-09-02 adds 2b.
5. Every agent call appears in LangSmith with its incident id.
6. The weekly chart shows the reported, recomputed and corrected series; verification shows 0 diffs reported vs recomputed; any bar drills down to its MQLs.
7. Breaking the system (a bad `DATABASE_URL` on dev) makes the watchdog email within 10 minutes.
8. `dev` and `prod` run on separate databases and the panel can open the `prod` URL without logging in.

## 12. The learning loop (detection mode `learning`)

`DETECTION_MODE=seeded` (default until the loop is verified) is the engine of sections 1 to 5: rules R-1a, R-2b, R-3a and the generic rule exist from the first day. `DETECTION_MODE=learning` starts with what the team knew in April and discovers the rest while the clock advances. The three known causes never appear in learning-mode code. They live only in `app/constants.py` (`ORACLE_CAUSE_COUNTS`) and in the oracle test, which grades the result.

Baseline in learning mode: The six steps exist in the API, but `routed` and `notified` stay `skipped` ("no check yet") until a check for them goes live. `capture`, `mql_created`, `sales_activity` and `status_updated` run from day one. The outcome column (`worked`, `unworked`, `within_window`) runs from day one too, and it is the signal that starts everything.

Each daily tick, after the active checks have run:

1. Notice. Unexplained inputs are those with outcome `unworked` and no failure from any active check or step before `sales_activity`. A failed system step has an engineering cause and goes to the step-failure path (the check catalog and, for a failure with no known cause, step 3 below on the failing inputs). Unexplained inputs with a closed sales window go to the sales-pattern path.
2. The table. One row per input, built by `big_table.sql` (a prototype is in `docs/prototypes/segment-search/`): submission, MQL, routing, alert, contact, account, owner, campaign, activity, opportunities and the first status change, all cut off at `as_of`. A submission pairs with an MQL of the same contact (the one it triggered, else the closest); a list import is its own row. Columns are grouped by what they describe (account, contact, origin, assignment) and the account is the most structural group: a lead with no account has none of the account's properties, which is one fact, not many (`has_account`).
3. Find segments, in four steps:
   - Plain-code scan (`app/learning/scan.py`, deterministic). For every value of every allowed column, find the earliest date from which all inputs of that value are unworked, with at least `WATCH_MIN` = 5 inputs after it. Output: one line per value with the date, the count after it and the unworked share before it.
   - Proposer (`gpt-4.1-mini`, temperature 0, one call). It sees the column groups and the scan lines and proposes up to 8 segments as `WHERE` clauses (up to three conditions, value lists, negation, no date columns). It is told to describe each fact once, at the most structural level, and that a good segment is entirely unworked after its date and is a rule a person could plausibly apply. It never proposes dates.
   - Backtest (plain code). Each segment gets its date by the same rule as the scan (earliest date from which it is 100% unworked, `WATCH_MIN` inputs or more). A segment that is not 100% pure goes once to a refine call, which sees what the worked inputs inside it have in common and revises the segment. Segments that mostly restate another (85% overlap) are dropped, keeping the purest, then the simplest.
   - Rater (`gpt-4.1-mini`, one call). It rates each remaining segment from 0 to 1 for being a real, deliberate pattern: size, purity, a visible change at the date, simplicity, and structural over incidental.
4. Watchlist. A segment rated `WATCH_CONFIDENCE` (0.5) or higher is registered as a watch item: segment, start date, counts, rating, rationale. Nothing alerts. Every tick, every `suspected` item is re-checked in plain code, with no model call. It becomes `dismissed` at once, with the reason and the input that disproved it, when any input of the segment dated after its start date was worked. It becomes `promoted` and opens an incident when it has `PROMOTE_MIN` = 15 or more unworked inputs after its date, none claimed by an open incident, and is still 100% pure; an unworked P1 input promotes its segment at 1. A promoted item carries the proposer's rationale into the diagnosis step. A segment of an item already on the list is never added twice. The models run when the scan finds at least one segment not on the list, at most once per tick.
5. Diagnose (S3's agent, LangGraph, traced in LangSmith). From the promoted segment it states hypotheses and verifies each with read-only queries limited to data up to `as_of`; supported, refuted or inconclusive, evidence kept. A short write-up for the sales leader (a question, not a ticket) comes from the same call.
6. Propose a prevention (`Proposal`): a check chosen from the catalog with its parameters, a backtest over the past (`caught`, `false_positives`), and a fix part (external request text plus the number of affected inputs). The proposal waits.
7. Approve (one click, `POST /api/proposals/{id}/approve`, actor stamped). The prevention part is internal: the check goes live at the approval time and appears in the `check_results` of every row it applies to, old rows included. The fix part is external: it becomes `awaiting_confirmation` until a person confirms it (`/confirm`, part `fix`). Reject needs a reason; there are no edits.
8. When the fix is confirmed, the incident resolves (`resolved_by` = the confirming person) and `monitoring_until` = `resolved_at` + 30 virtual days.
9. Confirm, daily for those 30 days: a deterministic count of new inputs flagged by the live check. A new flag after the fix opens a `prevention_breach` incident (`kind`, `check_id`) with the same severity, SLA and alert rules. After the window the incident is `archived`. `Proposal.monitoring` carries days checked and breaches.

Opportunities. Inputs with sales activity inside the window and no status change are not an incident: `GET /api/opportunities` counts them per week with the sample inputs, and the suggestion is to update the status automatically on activity. No alert.

Catalog: About 14 to 16 parameterized check templates over all the tables, written broadly (delivery failed on a channel, owner inactive at assignment, owner is the old AD of a territory change, form with submissions and no MQL, routed to the system queue, import with no alert, activity logged with no status change, a country with no territory, and others). At least four match nothing in the data, so a correct choice means something. A check is a pure function of the snapshot: same data and `as_of` give the same result.

Grading: `api/tests/test_oracle.py` replays learning mode to 2026-10-01 with `auto_approve` and checks, for each known cause: a proposal exists whose scope overlaps its items by at least 80%, the day it was proposed relative to the first bad item, and the number of wrong proposals. The same numbers go to LangSmith as an eval. Anything found beyond the three is reported as unscored.

Cut line: If the loop is not verified in time, `DETECTION_MODE=seeded` ships and this section reads as the design.
