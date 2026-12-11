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

## Round 5: UI redesign, then Vitor's review

State: acceptance passed (SPEC 11 items 1 to 6). Deployment is on hold: Vitor reviews the app locally first, and moving to Render and Netlify (`docs/deploy-runbook.md`) waits for his approval. Run locally with `bun run start` in `web/` (production build) and `uv run uvicorn app.main:app --port 8000` in `api/`.

Contract change merged for this round (director): `GET /api/events/activity?as_of=` returns `ActivitySeries` (a `DailyActivity` per day from 2026-04-01 to 2026-09-30: `healthy`, `in_progress`, `failed` counts of inputs by their day, verdicts as of `as_of`, plus `incidents_opened` and `alerts_sent`; days after `as_of` are zero). `GET /api/events` takes a new `day=YYYY-MM-DD` filter. Both are implemented and tested. Run `bun run gen:api` after rebasing.

### S4: redesign to the LangSmith / BetterStack structure

Ideal state, checked by looking at pixel captures of each page at 1440 px and at 390 px:

1. App shell. A left navigation column with Monitor, Incidents, Weekly and System, collapsible to icons only (shadcn `Sidebar`, state remembered across reloads). The main area has a top bar with breadcrumbs on the left, a search field in the middle (it searches the page's list: inputs by id, email, form or MQL id; incidents by id, cause or entity; focus with `/` or Cmd+K), and the page's relevant buttons on the right (for example refresh and export on Monitor; acknowledge and resolve on an incident). The look stays as agreed: white, monospace, few dividers, hierarchy by size and weight; color only where it carries meaning.
2. Monitor page, top: a daily column chart over the whole window from `/api/events/activity`, stacked by verdict (healthy, in progress, failed) in three clearly separate colors, with a quiet marker for days when an incident opened or alerts went out, a hover tooltip with the counts, and the days after `as_of` greyed out. Clicking a column filters the table to that day (the `day` param) and clicking it again clears the filter.
3. Monitor page, below the chart: the inputs table with slightly taller rows. Columns in this order: time, input, contact, verdict, then the detail columns (form or source, failed step, cause, priority, assigned to, incident, and the six step statuses). Keep the verdict, step and cause filters.
4. Clicking a Monitor row opens a right-side panel (a shadcn `Sheet` on the right, no page change) with everything about that row: header with id, time and verdict; contact and account; the six steps with reasons and the lookups behind each; the incident if any, with a link; a button to open the full page. The URL carries the selected id (for example `?event=S01105`) so a panel can be shared and the back button closes it. Laid out like a LangSmith run or BetterStack incident panel: a header, sections with small uppercase labels, key-value rows, no heavy borders.
5. Incidents page: the same shell, breadcrumbs, search and buttons; the list with the same table density; clicking a row opens the same kind of right-side panel with diagnosis, SLA, deliveries and timeline, deep-linkable the same way; keep the full incident page.
6. Time travel is hidden by default. Remove every time-travel control from the page chrome. A floating button at the bottom right shows a DeLorean; clicking it opens the time-travel controls as a centered floating bar at the bottom of the viewport (week stepper, slider, date field, play and speed, advance and the deliver checkbox, and everything that is in the bar today), and clicking the button again, or Escape, closes it. When `as_of` is not the frontier, a small chip in the top bar says so ("as of 2026-08-10") and clears on click. The DeLorean is an inline SVG you draw, a side-view silhouette that reads as a DeLorean at 40 px; view the rendered image before wiring it in, and say in your report that you did.
7. Weekly and System keep working inside the new shell with their breadcrumbs and search hidden or scoped sensibly.
8. `bun run lint` and `bun run build` pass. Verify with Interceptor pixel captures (Monitor with the panel open, Monitor with a day filter, Incidents with the panel open, the time bar open and closed, the sidebar collapsed, one page at 390 px). Reset the local database to the dry backfill first (`POST /api/sim/reset`, then `advance` to `2026-10-01T00:00:00Z` with `deliver=false`).
9. One PR into `dev`. Report in `docs/requests/s4-round-5-report.md` with what you verified and what you did not. If a field you need is missing from the API, write a request file instead of working around it.

## Round 6: deadline plan, new rules, the learning loop

Vitor presents at about 02:20 (UTC-3) on 2026-12-11. Clock times below are UTC-3. Rules for everyone:

- Nothing deploys until the end. Push branches and open PRs as usual; S5 freezes Vercel builds first (below). Do not run anything against the Neon databases or Vercel.
- Cut lines: Tier 1 merged into `dev` by 23:45; Tier 2 merged by 00:50; from 00:50 only deploy, backfill and rehearsal. If Tier 2 is not verified by 00:50, `DETECTION_MODE=seeded` ships and SPEC 12 reads as the design.
- Contract merged by the director (PR "round 6 contract"): `health` and `outcome` on every event (already computed in `pipeline/trace.py:health_outcome`), `IncidentSummary.kind/check_id/acknowledged_by/resolved_by/monitoring_until`, statuses `monitoring` and `archived`, `IncidentAction.actor`, `EventDetail.check_results`, `Check`, `Proposal` and friends, `AdvanceRequest.auto_approve`, and stub routes `GET /api/checks`, `GET /api/proposals`, `GET /api/proposals/{id}`, `POST /api/proposals/{id}/approve|reject|confirm` in `routers/proposals.py` (lists empty, actions answer 501). Run `bun run gen:api` after rebasing. SPEC sections 1, 3 and the new 12 hold the rules.
- Do not edit `schemas.py`. Ask in your report file.

### S5 (start now, small)

Ideal state: no Vercel build starts for any branch, `dev` and `prod` included, until the director says go. Verify by reading the project settings back through the API (do not test by pushing). The freeze is one reversible switch per project, documented in `docs/deploy-runbook.md`. Then write `scripts/deploy-day.sh` and a short `docs/deploy-day.md`: the exact order for the single deploy (Vitor upgrades to Vercel Pro; unfreeze; apply `scripts/db.sh setup` to the Neon dev and prod databases for the new tables; set `DETECTION_MODE` in both Vercel API projects; deploy `dev`, then `prod` after Vitor's yes; backfill each database with `deliver=false`; deep health check; watchdog repoint; screenshot of each deployed page). Dry-run every command that does not touch Vercel or Neon. Report in `docs/requests/s5-round-6-report.md`.

### S2 (engine and API): Tier 1 first, then Tier 2

Tier 1, one PR into `dev`, by 23:45:

1. Severity and SLA by value and priority only (SPEC 3, Incidents): critical $500k or more; high any P1 item or $250k or more; medium otherwise. Drop the cause-based and "fully broken" logic; keep escalation upward only. Update `api/tests` that assert the old severities.
2. Incident ids `INC-001` ... `INC-999`, one sequence by opening order across the whole table, stable across reruns; cause and entity stay in their own fields.
3. `acknowledged_by` and `resolved_by` from `IncidentAction.actor` (null actor stored as "unknown"), written to the incident and the timeline detail. Add the columns in `db/` migrations the way S1 does it.
4. Status derivation with `monitoring_until` (SPEC 3). With no prevention check live it stays `resolved`.

Tier 2, a second PR by 00:50 (SPEC 12 is the spec):

5. `DETECTION_MODE=seeded|learning` in config. In learning mode `routed` and `notified` are `skipped` with the reason "no check yet" until their check is live; the seeded rules do not run.
6. Tables `checks` and `proposals`; the registry with `active_from`; the catalog of about 14 to 16 templates as pure functions (`app/learning/catalog.py`), at least four that match nothing in the data; retroactive evaluation over old rows; `check_results` and `failed_checks` on events; a check that fails makes `health` failed.
7. The tick calls S3's `investigate` (below) for unexplained unworked inputs, stores the `Proposal`, opens an incident for it (scoped by the cut, or unscoped), and on approve: applies the check at the approval time (`prevention` becomes `applied`), puts the `fix` part in `awaiting_confirmation`. `confirm` with part `fix` resolves the incident and sets `monitoring_until` to 30 days later. Daily monitoring days; a new flag after the fix opens a `prevention_breach` incident (same id sequence, same severity and alert rules). `auto_approve` on advance approves and also confirms nothing (the fix waits for a person unless the oracle test sets a flag).
8. The proposals routes in `routers/proposals.py` become real. `POST /api/sim/reset` also empties `checks` and `proposals` (you may edit S1's `sim/clock.py` for that).
9. Tests for each of the above; the existing seeded tests keep passing. Report in `docs/requests/s2-round-6-report.md`.

### S3 (agent): start now, Tier 2 only

1. `app/learning/cuts.py`, deterministic and pure: `build_feature_table(snapshot) -> list[dict]` (one row per input, every entity joined, columns derived from the schema, numbers and dates bucketed) and `search_cuts(rows, min_support=15, purity=0.95, max_conditions=2, shuffles=20) -> CutResult` exactly as SPEC 12 step 2 describes (level-wise search, support pruning, stop at the first level with survivors, remove covered inputs and repeat, `chance_matches` from shuffled labels, unscoped when none). Unit tests with synthetic rows, including a case where only a two-condition cut explains the data and one where nothing does.
2. `app/agent/investigator.py`: `investigate(conn, snapshot, cut_result, as_of) -> Proposal` (the draft, without ids S2 assigns). A LangGraph graph: hypotheses from the shortlist, verification with read-only queries limited to data up to `as_of`, the choice of a catalog template and its parameters (the catalog is S2's `app/learning/catalog.py`; agree the template ids and parameter shape with S2 in a request file in the first 20 minutes), the backtest, the fix request text. `AGENT_MODE` rules as today (stub, live, cache_only; the 10 s cutoff and a template fallback that proposes nothing and marks the incident unscoped). Every call traced with tags `proposal`, `incident_id`, `env`.
3. `api/tests/test_oracle.py` and a LangSmith eval as SPEC 12 "Grading". Stub-mode results are enough for CI; run it live once and put the numbers in your report.
4. Report in `docs/requests/s3-round-6-report.md`.

### S4 (UI): round 6 goes on top of round 5

Rebase on `dev` when round 5 merges (or adapt if your files differ from what round 5 describes; Vitor and you have been changing things I have not seen). Ideal state, checked with Interceptor captures:

Tier 1, by 23:45:

1. First load asks for a name (a small dialog, stored in `localStorage`, editable from the sidebar footer). Every acknowledge, resolve, approve, reject and confirm sends it as `actor`; the incident panel shows who and when.
2. The table has two columns where the verdict was: `health` (`healthy` / `failed`) and `outcome` (`within window` / `worked` / `unworked`), with the row detail columns after them. The activity chart keeps `verdict` and its colors; its legend says "within window" where it said "in progress".
3. The time-travel bar (inside the DeLorean flow) has previous day, next day, previous Monday, next Monday. Going forward past the frontier runs an advance: show a confirmation that names the date range and the "send alerts" setting, default off.
4. Incident ids show as returned (`INC-001`). Status chips cover `monitoring` and `archived`; `prevention_breach` incidents carry a visible kind label.

Tier 2, by 00:50 (everything must render fine while the lists are empty):

5. The row panel lists `check_results` after the six steps, each with status, reason, lookups and the date the check went live.
6. The incident panel gets a Proposal section: the scope cut (conditions, support, purity, chance matches), hypotheses with their evidence, the backtest numbers, the prevention part and the fix part. Buttons: Approve, Reject (asks for a reason), and for a part in `awaiting_confirmation` a "Confirm fixed" button. A scoped-less proposal says so and offers no approve button. Monitoring progress (days checked of 30, breaches) shows after approval. An "Unscoped" label is not an error state.
7. `bun run lint` and `bun run build` pass. Report in `docs/requests/s4-round-6-report.md`.

### Director

I merge each PR when CI is green, rebase sessions on conflicts, and keep this file current. S1 stays closed.

## Round 7: Vitor's review of the running app

Clock times are UTC-3. Presentation about 02:20. Hard cut for merged code: 01:30. After that only deploy and rehearsal. Contract PR "round 7 contract" adds `EventSummary.incident_ids` and `ProposalDecision.part`; rebase on `dev` after it merges and run `bun run gen:api`. Do not edit `schemas.py`.

### S2 (API), small, by 01:10

1. Fill `EventSummary.incident_ids` for every row (any incident status, including archived), on list and detail.
2. `POST /api/proposals/{id}/approve|reject` honor `part`: `prevention` and `fix` are decided separately. Approving `prevention` applies the check; approving `fix` moves it to `awaiting_confirmation`. Rejecting one part leaves the other. Reject still needs a reason. Null `part` keeps today's behavior.
3. `GET /api/incidents/{id}` sample items already carry the total count; make sure the response has the full affected count so the UI can show "10 of 115".
4. Step labels in any API text (reasons, alert text, titles) use the noun form: MQL creation, routing, notification, sales activity, status update, capture. Keep ids unchanged.
5. Tests, report in `docs/requests/s2-round-7-report.md`.

### S4 (UI), by 01:30. Order of work = order of value; ship in small PRs

Ideal state, checked with Interceptor captures of every item:

Global
1. Step names show as nouns everywhere (tables, panels, chart legends, alerts text in the UI): Capture, MQL creation, Routing, Notification, Sales activity, Status update. One label map in `web/lib`, used everywhere.
2. Hover and selected-row gray is one token, a tad lighter than today, used by tables, panel rows and buttons. Hovered rows that were white now use the same token.
3. Sidebar: no layout shift. The nav icons keep the same vertical position open or closed; the collapse button sits above the Monitor item; the "Funnel Doctor" name never wraps (nowrap, clipped while the sidebar animates). On refresh the sidebar renders in its stored state from the first paint (read the state from a cookie or inline script before hydration) and the page shows no skeleton slide-in: a plain still placeholder, then data.
4. Remove the Refresh and Export buttons everywhere.

Monitor
5. Column headers are clickable filters: Priority, Health, Outcome (and Step columns if easy) open a checkbox list. Remove the three dropdowns.
6. Replace the Cause column with "Incident": the INC id(s) from `incident_ids`, or a dash. Health "failed" is regular weight, same as the rest. A "+ column" menu is a stretch goal; skip it unless time remains.
7. Chart shows the last 60 days only, one column per day, oldest drops off as the as-of date moves. Legend items are the only bright elements; hovering a legend item dims the other series. Outlier days (such as 19 May) are clipped: cap the y-axis near the typical maximum and draw the clipped column with a visible break near the top and a small label with the true number.
8. The chart header and the table header stay fixed; only table rows scroll; no empty space under the table.

Weekly
9. All three charts are XmR process behavior charts: line with a dot on each week, a center line and upper and lower natural process limits (mean ± 2.66 × average moving range), computed in the browser from the weekly series. Highlight signals: a point outside the limits, and 8 points in a row on one side of the center line. Reported and Corrected use two clearly different colors (no two grays). Legend uses the app's design tokens. The definitions section goes away; each definition becomes a tooltip on the series name. A one-line note under the title explains how to read the limits.

System
10. Each panel gets a title, one sentence on what it shows, and what a healthy state looks like next to the value ("expected: 0 failed in the last 24 h"). Failing values say so in words as well as color.

Incidents
11. Table uses the Monitor table's row padding and hover style. Header filters like Monitor: Severity, Status, SLA status (within / breached), Proposal state (none / proposed / prevention approved / fix awaiting / rejected). Resolved incidents under monitoring stay visible by default. All status and severity chips share one font weight. The SLA column shows time left or over, in days, hours and minutes, for the next due step (acknowledge, then resolve).
12. Panel header: INC id and state on the left; Acknowledge and Resolve buttons on the right, square corners, mono font. Next action is black (primary); the other is outlined and disabled. Resolve is disabled until acknowledged; Acknowledge is disabled after.
13. Date block: each field is label, then date, then a third line. Opened / Acknowledged / Resolved show the person on the third line; "Acknowledge by" / "Resolve by" show "3 h left", "2 h over" or "ok" on the third line. Nothing wraps. Acknowledged and resolved keep a visible record (who and when) forever, also if the deadline was missed.
14. Tabs: Timeline and Alerts are two tabs. "Affected sample" shows "10 of 115" next to its title.
15. Remove the Cause box (entity, step and cause repeat the hypothesis name) and the separate Diagnosis box. The tab and its sections are named after the loop: Scope, Diagnosis, Prevention, Fix (the Proposal content split into those four, short and readable). Hypothesis name, support data and root cause live in Diagnosis. Confidence belongs to the proposal and shows next to it.
16. Prevention and Fix each have their own Approve and Reject (reject asks for a reason), using `part`. Once the fix is approved, the Fix section lists the affected rows (from the incident sample, link to Monitor filtered by the incident) with a "Mark fixed" per proposal as today; per-row marking is out of scope.

Report in `docs/requests/s4-round-7-report.md`, listing each numbered item as done, partial or skipped.

### Director
Merge each PR on green CI. Vercel stays frozen. Deploy only after S4 and S2 are merged or 01:30, whichever comes first.

## Round 8: second review, new deadline

Vitor presents at 06:00 on 2026-12-11 (UTC-3). It is about 02:05. Code cut: 04:00. Deploy 04:00 to 05:15. Rehearsal 05:15 to 06:00. Small PRs, merged as they go green. Nothing deploys before the director says go.

### S4 (UI): checked with Interceptor captures this time, one capture per numbered item

Navigation and layout
1. The sidebar collapse button sits on the same row as the "Funnel Doctor" name, aligned right. Collapsed, the sidebar shows only the logo icon where the name was.
2. The main element has too much bottom padding; reduce it to normal page padding.
3. The whole page scrolls (not only the table body). Table header rows are sticky at the top of the viewport while the page scrolls, on every table.
4. Hovering a column header colors the whole header cell, using the shared hover token.

Monitor chart
5. A clipped outlier column reads clearly as clipped: a visible break near the top and the true number labeled; nothing may draw taller than the plot. Day labels and bars take no focus outline when clicked (remove the gray outline on the chart and its labels). The "last 60 days" label sits above the chart, right-aligned. The legend sits apart from the chart.

Incidents table
6. Opened is the first column. In the Incident cell, the INC id and step come first, highlighted; the incident name sits below in the muted style. Header cell width and height match Monitor. The SLA cell shows time left or over under the next-step label.
7. A filter that matches nothing keeps the table headers and shows "0 incidents" under them.

Weekly
8. Series tooltips explain in plain language; no SQL. Dots and rings in the legend look different, matching the chart. No verification section under the charts. Dots are not clickable: no focus outline, no navigation. Hover on a dot shows "Week of …" with reported and corrected values. Hovering a series keeps it bright and dims the other series, the limit lines and the bands, and the reverse.

Incident panel header
9. Row 1: incident name as the heading, severity chip, status chip, close X (nothing else). Row 2 left: "Incident" with the INC id, items count, value at stake; row 2 right: Acknowledge and Resolve buttons, smaller font. Row 3: Opened, Acknowledge by, Resolve by (each with its time-left or over line). Row 4: Acknowledged under Acknowledge by, Resolved under Resolve by, each with the person. Remove the "Actions applied at the simulation frontier" text.

Proposal tab (plain language everywhere; every number says what it counts)
10. Scope card: the condition reads as a sentence ("Contact has no account"). Support reads "15 of 137 unexplained inputs match" (or the real meaning from the data; check `Cut` in `schemas.py` and `docs/SPEC.md` section 12). Purity and chance matches get one plain line each. The card has no "proposed" badge (a scope is not proposed). Runner-up conditions show with their support and a one-line reason they ranked lower.
11. Prevention card: show the template as a heading, its name in words (not codes like NHK001 or `account_without_owner`), what it flags, "would have flagged N rows"; backtest as "caught X of Y known bad rows; Z false alarms; flags on average N days before the sales team noticed" (use the real fields from `Backtest`; label exactly what each means). Its status badge is "internal, proposed" with the number of rows it applies to in words.
12. Fix card: owner, status and the number of affected rows in words, plus the request text. The empty "obvious" check (string length and input length) is not shown as a proposal.
13. Affected sample rows are not clickable; only "See all in Monitor" is.
14. Timeline: each entry's JSON detail sits below its title, one property per line, monospace. Alert deliveries become a table: time column, alert type column, destination (channel or email) column, status; spaced apart. Every tab card gets enough bottom padding under its heading and the first row does not touch the heading when hovered.

Report each numbered item as done, partial or skipped in `docs/requests/s4-round-8-report.md`.

### S3 (cuts): by 03:15, small

1. Structural conditions beat attribute conditions: when two cuts tie on coverage and purity, prefer the one on a structural feature (has an account, has an owner, has a contact, a missing field) over one on an attribute value (status, tier, segment). Concretely: "has_account = false" must win over "status = none" when both explain the same rows. Add the unit test with exactly that case, and re-run the oracle grade.
2. Write two plain sentences each for support, purity, chance matches and runner-up ranking in `docs/requests/s3-round-8-report.md` so S4 can use the meaning verbatim. Name the exact fields.

### S2 (API)

Nothing new unless S4 or S3 asks. Stay available for fixes; keep PRs under 30 minutes.

### S5 (deploy)

1. Re-read `docs/deploy-day.md` against `dev` as it is now and list anything stale in `docs/requests/s5-round-8-report.md`.
2. Check whether Vercel Pro is active on both projects through the API (read only). Report yes or no.
3. Prepare, do not run, every deploy step. The director gives the go at 04:00.

### Director
Merge on green CI. Check the count question: totals differ by as-of date (860 at 08-07, 1,187 at 09-30; outcome counts add up).

## Round 9: grouping, trickle causes, free-mail, replay to 2026-10-08

Code cut 04:30, deploy 04:30 to 05:30, rehearsal to 06:00. Contract PR "round 9 contract" adds the outcome `excluded` and edits SPEC section 1 and 3; rebase on `dev` after it merges and run `bun run gen:api`.

### S2 (engine), by 04:15

1. Group incidents by root cause (SPEC 3): 1a by the marketing_ops_changelog change that explains the form outage (both v2 forms in one incident); 2b by the territory change (all its old ADs in one incident); 3a by channel; generic by step and form. Cause and entity stay in their own fields; the title names the group ("2 v2 forms never become MQLs", "MQLs routed to 3 ADs who left the territory").
2. Findings of the same key attach to the existing incident at any rate (also while it is open after a quiet stretch). The 15-findings rule is for opening only, over a 28-day window (`GENERIC_WINDOW`). If the incident was resolved by a person, a later finding opens a `prevention_breach` incident (same id sequence, `check_id` null in seeded mode). Check the quiet auto-resolve does not close incidents that still receive trickle findings. Backtest 14 and 28 days on the full history; report the incident count for each. Pick 28 unless it opens more than 15 incidents in total. The three known causes must keep their incidents.
3. Free-mail never-MQLs: a submission with no MQL from a free-mail domain, submitted after the last free-mail MQL (derived from data up to `as_of`; no fixed date in code), gets `mql_created` skipped with the reason "free-mail submissions stopped creating MQLs after <date>; treated as intentional", `health` healthy and `outcome` `excluded`. It opens no incident and counts in no unworked total (monitor, weekly, alerts). Expected at 2026-10-08: 808 unworked, 32 excluded.
4. Replay end: `SIM_END` becomes 2026-10-09T00:00:00Z (last tick 2026-10-08 23:59:59 UTC) in `constants.py`, the migration default and every place that assumes 2026-10-01 (`routers/events.py`, weekly, `engine/read.py`, the learning oracle). No inputs exist after 2026-09-30; windows close up to 2026-10-07, the status and activity data runs to 2026-10-05. Check the weekly chart's last week turns final and report how counts at 2026-10-08 compare with 2026-09-30.
5. Tests and `docs/requests/s2-round-9-report.md` with the before and after table for incidents.

### S4 (UI), by 04:15, small

1. The time bar, charts and any date limit end at 2026-10-08. The Monitor chart's last 60 days end there.
2. Outcome gets the value `excluded` (label "expected non-MQL"): in the filter, the chip and the row panel. Nothing else changes.
3. Incident titles and the incident panel work when one incident carries several entities (list them in the Entity line, no layout break).
4. Report in `docs/requests/s4-round-9-report.md`.

### S5, after S2 merges

Backfill targets become 2026-10-09T00:00:00Z for dev; prod stays 2026-08-06. Update `deploy-day.sh`, `docs/deploy-day.md` and the oracle replay date. Confirm through a scratch run.

### S3

The oracle grade replays to 2026-10-09; re-run it after S2 merges and report recall per cause. Nothing else.

### Round 9b (S2 only), PR within 20 minutes

Vitor chose option A. Generic incidents open only for steps that break the system: `capture`, `mql_created`, `routed`, `notified`. Findings at `sales_activity` (and `status_updated`, already excluded) never open or join a generic incident; those rows stay `unworked` in Monitor and in the counts. Keep the 28-day opening window, attach-at-any-rate, `prevention_breach` and the three known-cause incidents as they are. Expected at 2026-10-08 in seeded mode: 6 incidents, in opening order: queue (2026-05-19), list import (2026-05-19), queue (July), 1a, 3a, 2b. Update SPEC section 3 (the sentence on the generic rule), the affected tests, and report the before and after table in `docs/requests/s2-round-9-report.md`. Tell S5 when merged so the scratch run is repeated (expect 6 incidents in seeded mode, 6 in learning mode).

## Round 10: last small changes (hard cut 05:45; do items 6, 3 and 5 first, the rest only if time remains and CI is green)

### S4 (UI), small PRs, merge-ready by 05:30

1. Monitor chart: the legend (colored layers) sits above the chart. Hovering a legend item keeps it bright and dims the rest (as today).
2. Row panel: label column on the left, value column on the right. A value read from another table (account, owner, form, MQL) is styled apart from the row's own values (muted label with the source table, for example "account.name"), so lookups never blend into plain values. Show every field the trace holds, including contact id matched to account, with a dash for missing values; list in the report any field the API does not return so S2 can add it.
3. Incident panel: remove the "Entity" line.
4. System page: next to each value show what is expected ("API health: expected ok", "Environment: expected prod or dev", "Version: expected a commit id"); when the version is unknown, show "unknown" in the failing style with the expected line.
5. Time bar: two groups separated by a vertical divider. As-of group: previous Monday, previous day, date, next day, next Monday. Frontier group: the same five controls. Moving the frontier forward runs the advance confirmation as today; moving it back is not allowed and stays disabled.
6. Password managers: the search and filter inputs on Monitor and Incidents must not look like email fields. Use `type="search"`, `autoComplete="off"`, a neutral `name`, and the attributes `data-1p-ignore`, `data-lpignore="true"`, `data-bwignore="true"`, `data-form-type="other"`. Capture the inputs' attributes in the report.
7. Report in `docs/requests/s4-round-10-report.md`: each item done, partial or skipped.

### S2 (API), by 05:20

1. `docs/error-messages.md`: every reason text a row step or a check can produce (all `reason` and detail strings in `pipeline/trace.py`, the rules, the alert text and the diagnosis fallbacks), grouped by step, one line each, with the condition that triggers it. Vitor will rewrite them; do not change any text.
2. Return any field S4 lists as missing from the row detail (`EventDetail`) if it is a small addition; otherwise say so in the report. Do not edit `schemas.py`; ask the director.
3. Confirm in the report: a finding that arrives after a person resolved an incident opens a `prevention_breach` incident and sends an alert on that day (already built in round 9).

### Not in this round
The "agentic owner" and "generic solution text" request and the left-nav fade effect are unclear; the director will ask Vitor after the presentation.

## Round 11 (S4 only): both right-side panels first

Round 10 was cut to three items and the panels were left out by mistake. They come first now. Do them in this order, one PR each, merge-ready as soon as CI is green.

### S4 (UI)

1. Row panel (opens when a Monitor row is clicked). Two columns: label on the left, value on the right. A value read from another table (account, owner, form, MQL, contact) is styled apart from the row's own values: muted, with its source table under the label, for example `account.name`. Show every field the trace holds, including the contact id matched to the account, and a dash for a missing value. List in `docs/requests/s4-round-11-report.md` any field the API does not return, so S2 can add it.
2. Incident panel: Same two-column layout as the row panel. The "Entity" line is gone (PR #59 does this; keep it). Keep the diagnosis, the SLA and the action buttons as they are.
3. Weekly page, Reported and Corrected: The definitions show on hover only (tooltip on the legend label and on the series name in the chart tooltip). No definition text sits permanently on the page.
4. System page: Next to each value show what is expected: `API health: expected ok`, `Environment: expected prod or dev`, `Version: expected a commit id`. A version of "unknown" shows in the failing style, with the expected line beside it.
5. Report in `docs/requests/s4-round-11-report.md`: each item done, partial or skipped.

Not in this round: the "agentic owner" and generic solution text, and the left-nav fade. I will ask Vitor about both.

## Round 11b (S2 only): fill the empty row-panel fields

No contract change. S4's panel already reads these from the lookup result rows in `steps_detail` when they are present, so S2 only adds the values to the lookups (`schemas.py` stays untouched; if a field truly needs a new schema field, stop and ask the director).

1. Contact `first_name` and `last_name`, where the trace says the contact is read.
2. `current_owner` and `owner_at_mql` (account owner now, and at the MQL date).
3. `source` (form_submissions.source) and `status_today` (mql_events.status_today).
4. `assigned_by` from routing_log; when the routing lookup is empty, say so in the lookup instead of omitting it.

Add a test for each field. Report in `docs/requests/s2-round-11-report.md`. PR into `dev`, merge-ready when CI is green.

## Round 11c (S4 only): contact names in the row panel

S2's PR #66 is merged. The `mql_created` step now carries a `contacts` lookup with `first_name` and `last_name`. The row panel hardcodes null for both; read them from that lookup, show a dash when it is empty, and leave every other field as it is. One small PR into `dev`, report in `docs/requests/s4-round-11-report.md`.

## Round 12

Contract: `IncidentDetail.scope` (same `Cut` shape as a proposal's scope) is new; `docs/openapi.json` and `web/lib/api-types.ts` are regenerated in this PR. Vitor reverted most of S4's round 11 work; do only what is listed here.

### S2 (API)

Seeded mode has no proposal, so fill `IncidentDetail.scope` from the incident's own findings. Reuse S3's cut search (`app/learning/cuts.py`, `search_cuts`), run on the feature table with the incident's affected items as the positive label, and return the best pure cut; null when none is found. Do not write a proposal or a check. Learning mode keeps the proposal's scope and leaves `scope` null. Tests: the three known incidents return a scope that names their cause (1a: the v2 form ids; 2b: the three departed ADs; 3a: the #mql-emea channel). Report in `docs/requests/s2-round-12-report.md`.

### S4 (UI)

1. Incident panel, Proposal tab: the Scope section shows the pattern of the affected sample: the condition text of `incident.scope` (for example the same text the proposal scope shows), "{support} of the {total} inputs that match went unworked". No "proposed" label, no approve or reject buttons in seeded mode. Until S2's PR merges, show a dash.
2. Weekly page: hovering the charts and their lines dims nothing. The dimming and opacity change happen only when hovering the "Reported" and "Corrected" labels in the page description area. Tooltips on the chart stay.
3. Monitor page: the chart legend moves above the chart. Remove the text "column cut off at the top; its true total is printed above it".
4. Time-travel floating bar: remove the slider, the play button and the speed button ("1x").
5. Report in `docs/requests/s4-round-12-report.md`.

The lists Vitor asked for (diagnosis values, error-message values) are in `docs/review-texts.md`.

## Round 13: the segment method, the watchlist, and Vitor's list

Read SPEC sections 2, 3, 5 and 12 first: they now describe the new method, the rewind, the incident changes and the Slack follow-ups. The prototype and its README are in `docs/prototypes/segment-search/`. Two images Vitor chose are in `docs/requests/assets/`. Vitor decided: rewind erases what came after, and it works on every environment. Work locally first. When Vitor is happy locally, S5 pushes to `dev`; `prod` waits for Vitor's yes each time. One PR per session into `dev`, a report in `docs/requests/<session>-round-13-report.md` naming what you verified and what you did not. A question goes to me in a request file, never a guess.

Contract (director, new in this round; regenerate `docs/openapi.json` and `web/lib/api-types.ts` in the PR that adds it, S3 first):

- `GET /api/watchlist?as_of=&status=` returns `WatchItem[]`: `id`, `segment` (the same `Cut` shape as a proposal scope, plus `where_text`), `start_date`, `n_after`, `unworked_after`, `share_before`, `confidence`, `rationale`, `status` (`suspected`, `promoted`, `dismissed`), `first_seen_at`, `last_checked_at`, `dismissed_at`, `dismissed_reason`, `disproved_by_item_id`, `promoted_incident_id`.
- `GET /api/opportunities?as_of=` returns per week the count of inputs with sales activity in the window and no status change, with up to 5 sample inputs, and the total.
- `POST /api/sim/rewind {to}` (SPEC 2). Returns the new `SimState`.
- `Incident.status` loses the auto `resolved` for seeded incidents; nothing else about it changes.

### S1 (simulator)

1. `POST /api/sim/rewind {to}` as SPEC section 2 describes. Erase every derived row stamped after the end of day `to`, including the S3 tables (`proposals`, `checks`, watchlist) and their rows' dependents; reopen incidents resolved after it. Add a test that advances to a day, rewinds three days, advances again, and gets the same incident ids, counts and diagnoses cache keys as the first pass.
2. Everything else in S1's area stays.

### S2 (detection, seeded mode)

1. Remove auto-resolve (SPEC 3, Incidents). Delete `_auto_resolve` and its callers, and the "quiet auto-resolves reopen nothing" branch. A person's resolve starts the 30 monitoring days; the first new finding of the same group in that window opens a `prevention_breach` incident and alerts at once. That path exists for manual resolves: make it the only one and cover it with a test.
2. Generic incidents group by step and failure reason, not by form (SPEC 3). The generic entity key for routing stays the reason; for the other steps it is the step alone. Expect one routing incident for the unassigned queue where there were two. Update `test_oracle.py` and the rule tests; the replay to 2026-10-08 must still give 808 unworked and 32 excluded.
3. `GET /api/opportunities` (contract above). Plain code over the trace: activity inside the window and no status change.
4. Do not touch the learning loop; S3 owns it.

### S3 (learning mode, agent and delivery)

1. Replace the learning loop's scope and hypothesis steps with the method of SPEC section 12, steps 1 to 5. Remove `search_cuts` from the learning path (S2's seeded `IncidentDetail.scope` keeps using it) and retire the investigator's free-form hypothesis step in favor of the proposer, refine and rater calls. Keep everything from SPEC step 6 on exactly as it is: the proposal with its catalog check and backtest, approval, the fix confirmation, 30 monitoring days and the breach incident.
2. New tables and the `WatchItem` API (contract above). The re-check each tick is plain code; a model call happens only when the scan finds a segment not on the list, at most once per tick. A dismissed item records the input that disproved it.
3. Models: `gpt-4.1-mini`, temperature 0, 60 s timeout, traced in LangSmith, cached by the hash of their inputs like diagnoses. Tests use a stub that returns fixed JSON. The proposer's column groups and instructions come from SPEC 12 step 3; the groups are data in one module, so columns can be added without touching the prompt.
4. Constants in `app/constants.py`: `WATCH_MIN = 5`, `WATCH_CONFIDENCE = 0.5`, `PROMOTE_MIN = 15`, `OVERLAP_DROP = 0.85`.
5. Grade it: extend `test_oracle.py` with the newsletter pattern (starts 2026-06-30), the tier pattern (starts 2026-07-01; tier D or not set, priority not P1, any form but the newsletter) and customers never worked. For each: the day it reached the watchlist, the day it was promoted, the date error (target 7 days or less), and the count of watch items that matched nothing known. Report the numbers.
6. Slack follow-ups (SPEC 5): a follow-up in a thread never repeats the first message. It says what changed in one or two lines ("Still open after 4 days, 61 findings now, was 52", "The 24-hour SLA passed", "A finding arrived 3 days after the fix"). Use S3's existing `thread_ref`; the email follows the same text.
7. The two generic step-failure incidents get the same pipeline, restricted to the failing inputs, as the cause finder when no rule explains them (the table's `step_failed` column).

### S4 (UI)

1. Time-travel button: replace the DeLorean with `docs/requests/assets/time-travel.png`, same size and place.
2. Sidebar logo and favicon: `docs/requests/assets/funnel-doctor-icon.png` replaces the icon left of "Funnel Doctor", at the same size, and is the site's favicon (`web/app/icon.png`; remove the old `favicon.ico`).
3. Time-travel bar: remove the empty space where the slider was; the bar is as wide as its content.
4. Frontier back buttons: previous Monday and previous day work and call `POST /api/sim/rewind`. Ask first (a dialog: "This erases everything after <date>. Alerts will be sent again when you advance."). After it succeeds, if `as_of` is later than the new frontier, set `as_of` to the frontier. Update the buttons' titles.
5. Incidents page: three tabs. `Incidents` (as now), `Watchlist` (the `WatchItem` list: segment text, start date, counts, rating, status badge; a dismissed item shows its reason and the input that disproved it; promoted items link to their incident; filter by status) and `Opportunities` (the weekly counts and samples). In seeded mode the Watchlist tab shows an empty state saying the watchlist belongs to learning mode.
6. System page: a new tab `How it works`. Vitor presents from it. S4 builds it from `docs/how-it-works.md` and the two SVG figures in `docs/how-it-works/` (merged). It has the same figures as the artifact page: the six steps and incident grouping, the learning mode method, the model calls table and the thresholds table.
7. Use the mock data until S3's and S2's endpoints merge.

### S5 (infra)

Nothing until the code is merged and Vitor is happy locally. Then: PR `dev` after CI, a hosted replay to 2026-10-08 on dev, the verify and screenshots, and a report. `prod` waits for Vitor.

### Director

I rewrite the artifact page (seeded structure, the method with its rules, the query) and write `docs/how-it-works.md`.

### Round 13 answers (director)

Merged: #80 (S2) and #76 (S5, deploy-day fixes). Next to merge, in this order: #82 (S1), then #79 (S3), then #81 (S4). Whoever merges second regenerates `docs/openapi.json` and `web/lib/api-types.ts` after rebasing on `dev`.

- S2, opportunities schema: yes to all three. Move `OpportunityWeek` and `Opportunities` into `schemas.py` (you may edit it for this), keep the names `weeks`, `week_start`, `count`, `sample_items`, `total`, and keep the one line in `main.py`. Small PR into `dev`, regenerate the two generated files. Also check that your seeded `monitoring` and `archived` statuses show correctly in the web panel (S4 reads them) and report what you saw.
- S4, opportunities shape: the real field names are `weeks[].week_start`, `weeks[].count`, `weeks[].sample_items` (an `EventSummary` list) and `total`, newest week last (oldest first, as S2 returns it; sort in the UI if you want newest first). Drop your guess and read the generated type once S2's follow-up merges.
- S1, `detection_mode`: add `detection_mode` (`seeded` or `learning`) to `SimState` (`GET /api/sim`) in your PR, read from the config. S4 reads it for the empty watchlist text.
- S1, `to` format: accept both `YYYY-MM-DD` and a full timestamp, using the date part in UTC. S4 sends the end of the day.
- S1 to S3 (tables): the answers to your three questions are with S3's report; until S3 replies, S1 leaves the test as it is. For a watch item that was `suspected` at the target day and dismissed or promoted after it, the rewind puts it back to `suspected`. S3 adds the reverting function in a file S3 owns and the table names to `RESET_AND_REWIND_EXTRA` in S3's PR. `/api/opportunities` is computed, so it needs nothing.
- S1: after #80 is merged (it is), run your rewind test again on the new breach and monitoring rules and report.
- S5: every database needs `scripts/db.sh migrate <url>` before rewind is called, including Neon dev. Add it to your run list for the hosted replay. A resolved seeded incident now reads `monitoring` and then `archived`; adjust your verify steps to that.

