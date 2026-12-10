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
- Verdict: `failed` (any step failed), `in_progress` (none failed, some pending), `healthy` (all ok).

## 2. Time: a virtual clock and a frontier

- The data covers 2026-04-01 to 2026-09-30 (UTC). `sim_state` holds `sim_start`, `sim_end`, `frontier`, `tick_seconds` (86400: one daily check).
- Every read endpoint takes `as_of` (default: the frontier). The system must show exactly what it would have known at that moment. See `api/app/asof.py` for the traps: several columns in the source describe *today* (`status_today`, `current_owner`, `accounts.ad_owner`, `team.active`).
- Time travel is a filter. Derived state (incidents, findings, deliveries) carries virtual timestamps; reading at an earlier `as_of` just hides what had not happened yet. Nothing is recomputed or deleted when you go back.
- Advancing is the only thing that writes. `POST /api/sim/advance {to, deliver}` runs one tick per day from the frontier to `to`, each stamped 23:59:59 UTC of that day (so a rule that fires on day D is visible at any `as_of` on D after that moment); each tick evaluates the rules as of that day, opens/updates/resolves incidents, asks the agent for a diagnosis, and sends alerts (Slack and email) when `deliver` is true. Idempotent: ticking a day twice changes nothing. Alerts are sent only the first time the frontier passes a moment.
- A backfill from `sim_start` to `sim_end` runs with `deliver=false`, so the demo can start with history in place without spamming Slack. During the presentation, advance with `deliver=true` to show the real alerts arrive.
- `POST /api/sim/reset` empties the derived tables and moves the frontier back to `sim_start`.

## 3. Detection

### Rules

A rule is a pure function `evaluate(conn, as_of) -> list[Finding]` (`app/engine/types.py`). Same data and same `as_of` give the same findings. No LLM is involved in detection.

| Rule | cause_id | step | Finding (one per item) | entity_key (defines the incident) |
|---|---|---|---|---|
| R-1a | `1a` | mql_created | a submission with no MQL on a form that created no MQL in the trailing 14 days and has 3+ unmatched submissions (a form outage). `found_at` = submission time + 15 min | `form_id` |
| R-2b | `2b` | routed | an MQL assigned to the `old_ad` of a territory change whose `effective_date` is on or before the MQL date (the EDA definition). Evidence includes `team.active/end_date` of that AD. `found_at` = `assigned_at` | the old AD's `user_id` |
| R-3a | `3a` | notified | a `notifications_log` row with `delivered = false`. `found_at` = `sent_at` | `channel` |
| generic | `generic:<step>` | any | any item whose step failed and that no specific rule claimed (partial form failures such as the free-mail newsletter submissions, customer accounts, no activity, status not updated, import with no alert, SYS-QUEUE routing) | `<step>:<form_id or reason>` |

Work logged inside the response window with the status never updated is a pending fix (cause 5), not an alert: the weekly `corrected` series counts it as worked, and no incident opens for it. An item with no activity and no status change still alerts.

The generic rule opens an incident only at 15+ findings for the same entity within 7 days (`GENERIC_MIN_FINDINGS` in `engine/runner.py`), so a single stray failure does not page anyone. Specific rules open on the first finding.

### Incidents

- One incident per `(cause_id, entity_key)` episode. Findings attach to it (`incident_findings`); count and value at any `as_of` = findings with `found_at <= as_of`.
- `opened_at` = the tick at which the first finding was seen. Status is derived from timestamps, never stored: `resolved` if `resolved_at <= as_of`; else `acknowledged` if `acknowledged_at <= as_of`; else `open`.
- Auto-resolve: an incident resolves when its entity has produced no new finding for 7 days *and* the rule's condition no longer holds for new events. In this dataset 1a, 2b and 3a never recover, so they stay open and breach their SLAs: that is the point of the demo. Manual `acknowledge` and `resolve` set the timestamp to the frontier.
- Severity and SLA (`app/sla.py`): critical = a stage is fully broken (a form with zero MQLs, a channel with 100% failures); high = a segment is affected or value at stake is at least $250k; medium = everything else. SLA hours are virtual: critical ack 4h / resolve 24h, high 24h / 72h, medium 72h / 168h. The first tick after `sla_*_due_at` passes records an `sla_breach` event and sends one `sla_breach` alert.
- Value at stake = `VALUE_PER_LEAD_USD` ($34,166) per finding whose account is tier A, B or C; $0 otherwise (the Prioritization tab of the EDA).
- Timeline events (`incident_events`): `detected`, `diagnosed`, `alert_sent`, `alert_failed`, `acknowledged`, `sla_breach`, `updated`, `resolved`.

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
- Batching: an incident is P1 when any of its findings is a P1 item (demo or partner form), otherwise P2. P1 incidents alert one by one, as they open. P2 incidents opened on the same tick are grouped into one alert per day, listing each incident with its own diagnosis. Follow-ups (SLA breach, resolution) stay per incident, threaded under that incident's first message.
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
