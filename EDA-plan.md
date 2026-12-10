# EDA plan: why MQLs aren't worked

Created 2026-12-08. Data: Postgres database `quillon` (rebuild with `db/load.sh` from `packet/`). Package description: `packet/README.md`.

## Goal

Final deliverable: of the X MQLs that were not worked in their response window, how many were not worked because of each cause (Table A), and which causes explain the drop from the week of 2026-08-17 (Table B). Everything else in this plan exists to make those two tables trustworthy.

The plan has three layers, run in this order:

1. Measurement: is the "worked" number right?
2. Scoping: how big is the problem, where, and when?
3. Investigation: which cause explains it, grouped by step of the MQL path (creation, routing, notification, seller action, status recording).

## Definitions

- Worked: the MQL's status moved off `MQL` (any new status, by anyone) within the response window counted from `mql_events.mql_timestamp`.
- Response window: P1 = 24 hours; P2 = 5 days, from `mql_events.priority`. P1 = demo and partner forms; every other form and all list imports = P2.
- Window variants: calendar (P2 = 120 hours) and business (P2 = 5 weekdays, Mon to Fri, no holiday table available). Compute both. The headline uses the variant that reproduces `weekly_report` exactly (M1); if none does, it uses business days, as the README states.
- X: MQLs not worked. About 760 (sum of `weekly_report.mqls_worked` = 347) to 794 (calendar recompute = 313 worked) of 1,107, depending on definition.
- Pre-drop period: MQL weeks 2026-03-30 to 2026-08-10 (20 weeks, 875 MQLs). Post-drop period: 2026-08-17 to 2026-09-28 (7 weeks, 232 MQLs). There is no transition period. Weeks start Monday, UTC.
- Process behavior chart (XmR) on weekly worked %, with limits computed from the 18 stable weeks 2026-03-30 to 2026-07-27: mean 38.4%, limits 8.4% to 68.4%, mean moving range 11.3, moving-range limit 36.9. Signal rules: a point outside the limits, or 8 consecutive points on one side of the mean.

## Established so far

Do not re-derive; reproduce only as a sanity check.

- Calendar recompute: P1 worked 61 of 112 (54.5%); P2 worked 252 of 995 (25.3%).
- `weekly_report.mqls_created` matches raw counts in all 27 weeks. `mqls_worked` is higher than the calendar recompute in 18 of 27 weeks (by 1 to 4) and never lower.
- Weekly worked % is stable until 2026-07-27 and steps down from the week of 2026-08-17 (last 7 weeks average 14.8%). Only 2026-09-14 (7.3%) falls outside the limits.
- Created per week fell from 43.8 (39.5 without the 2026-05-18 spike) to 33.1; worked per week fell from 15.7 to 4.7. The drop is mostly in the worked count.
- The week of 2026-05-18 has 124 MQLs created and 19 worked, which is inside the limits.
- 14 MQLs have status `Converted`, all set by `lead_routing_tool`, 15.2 to 22.3 days after the MQL, none inside a response window.
- Pre-checks that passed on all 1,107 MQLs: `status_today` equals the last `new_status` in `mql_status_history`; `owner_at_mql` equals `routing_log.assigned_to`; `current_owner` equals `owner_at_mql`.
- Notifications: exactly 1 per MQL for the 1,030 form MQLs; none for the 77 list imports. 61 undelivered, all `#mql-emea`, `channel_not_found`, 2026-08-18 to 2026-09-30.
- Owners at MQL: 977 active ADs, 28 inactive ADs, 102 `SYS-QUEUE`.
- 80 form submissions have no MQL: `frm_demo_v2` 28 and `frm_contact_v2` 20 (all from 2026-08-05, zero MQLs ever), `frm_newsletter` 20, `frm_gated_buyers_guide` 12.
- `ad_activity` has only 379 rows for the whole window.

## Hypotheses

IDs are stable. "Spec" says what to do with the data; it is the brief for one SQL query (or a small set). "Refuted if / output" says what result invalidates the hypothesis, or what a scoping query must output.

### Measurement: is the number right?

| ID | Hypothesis | Spec | Refuted if / output |
|---|---|---|---|
| M1 | `weekly_report` doesn't follow the stated rule (business vs calendar days, who counts). | Rebuild `weekly_report` from raw tables: created = MQLs per Monday-start week of `mql_timestamp` (UTC); worked under variants V1 calendar window, V2 business-day window for P2, V3 = V2 excluding `Disqualified`, V4 = `status_today <> 'MQL'` ignoring the window, V5 = first change made by an AD only. Compare each variant to the report week by week (difference in created, worked, worked_pct). | Refuted if the report equals the README rule (V2) in every week. Output: the variant with the fewest differing weeks, and the list of weeks that differ. |
| M2 | "Worked" counts moves by anyone (AE, tool) and any status (incl. Disqualified), which may not mean sales work. | Among MQLs worked in-window, count by `changed_by` and `new_status`. Recompute the worked rate counting only: (a) AD-made changes, (b) AD-made changes excluding `Disqualified`. Also list `ad_activity` users for the same MQLs (AD vs AE vs other). | Refuted if the rate under (a) and (b) is within 2 points of the headline in both periods. |
| M3 | Duplicate MQL events per person inflate the denominator. | Count contacts with more than 1 `mql_events` row; gap in days between events; status of the earlier ones. Recompute the rate keeping one MQL per contact per 30 days (the first). | Refuted if the deduplicated rate is within 1 point of the headline. |
| M4 | The derived table `mql_events` doesn't agree with its source tables or rules. | Check, each as its own count of violations: (a) `status_today` = last `new_status` in history [passed: 0 of 1,107]; (b) `owner_at_mql` = `routing_log.assigned_to` [passed], `current_owner` = `owner_at_mql` [passed]; (c) history chain continuous: first row per MQL has `old_status` NULL and `new_status` `MQL`, each `old_status` = previous `new_status`, exactly one initial row per MQL; (d) `mql_timestamp` = timestamp of `trigger_submission_id`, and `contact_id` matches the submission's; (e) priority = rule (demo, partner = P1; else P2; imports P2); (f) `source = 'list_import'` iff `trigger_form_id` IS NULL; (g) no `changed_at`, `assigned_at` or `sent_at` earlier than `mql_timestamp`. | Refuted if every check returns 0 violations. Output: violations per check. |

M1 covers `weekly_report` (derived); M4 covers `mql_events` (derived).

### Scoping: how big, where, when?

| ID | Question | Spec | Output |
|---|---|---|---|
| S1 | How is the rate distributed? | Worked rate (both window variants), n and worked count, for pre-drop and post-drop periods and their change, cut by: priority; owner region; contact country; trigger form; source; campaign (via `trigger_submission_id` → `form_submissions.campaign_id`); `product_interest`; account `fit_tier`; account `customer_status`; owner AD; owner active flag. | One table per cut. Highlights the cuts with the largest change. |
| S2 | Are unworked MQLs late or never touched? | For each MQL, hours from `mql_timestamp` to the first status change off `MQL` (through the pull date 2026-10-08), bucketed: within window; 1x to 2x window; over 2x; never. By priority and period. | Share late vs never; median lateness for the late ones. |
| S3 | Do the fluctuations line up with the marketing ops changelog and territory changes? | Weekly series (created, worked, rate, XmR signals) and, for each date in `marketing_ops_changelog` plus 2026-09-01 in `territory_changes`: worked rate and worked count 4 weeks before vs 4 weeks after (by MQL week), overall and by owner region. Also the daily worked rate for MQLs created 2026-08-03 to 2026-08-31 to date the step. | Table of event vs before/after change; the date the step starts. Ruling an event out is possible; proving one is not. |
| S4 | Is the drop in the numerator or the denominator? | Created and worked counts per week; mean per week for pre-drop vs post-drop; also split created by source (form vs import). | Table: created and worked per week, both periods, and percentage change. |
| S5 | Which segments are structurally different? | Count MQLs and worked rate for: list imports; owner `SYS-QUEUE`; routing reason `no_region_match`; contacts without `account_id`; owner inactive AD; no alert; alert undelivered; customer accounts. Overlap matrix between segments. | Segment sizes and rates; overlaps. |
| S6 | Does it matter (pipeline from worked vs unworked MQLs)? | Precondition: join `opportunities.contact_id` to MQL contacts with `created_date` on or after the MQL; count opportunities for worked and for unworked MQLs. If both groups have at least 10, report opportunity rate per group by priority. | Not applicable if the precondition fails. |

### Investigation: why aren't they worked?

| Step | ID | Hypothesis | Spec | Refuted if / output |
|---|---|---|---|---|
| 1. Creation | I1 | The badge-scan list import floods the queue with leads that have no form intent. | Flag `source = 'list_import'`. Import dates and counts. Worked rate of imports vs form MQLs in the same weeks. Recompute weekly worked % excluding imports. Report jointly with I10 (every import has no alert, so the two can't be separated). | Refuted if imports' rate is within 5 points of form MQLs, or the post-08-17 step is unchanged when imports are excluded. |
| | I2 | Low-intent MQLs (newsletter, webinar, gated content) are worked less than hand-raisers. | Map `trigger_form_id` to groups (hand-raiser: demo, partner, contact; gated; webinar; newsletter). Worked rate by group and by campaign, pre-drop vs post-drop; mix of groups over time. | Refuted if group rates are within 5 points of each other and the mix didn't shift between periods. |
| | I3 | Beacon MQLs (since 2026-08-14) fall outside what ADs prioritize. | Flag `product_interest = 'Beacon'` (via trigger submission) or `frm_gated_beacon_brief`. Share of volume and worked rate vs Sentinel MQLs in the same weeks. | Refuted if rates are within 5 points. |
| | I4 | The ESP change (2026-04-14) altered newsletter MQLs. | Weekly newsletter-trigger MQL count and worked rate, 4 weeks before vs 4 weeks after 2026-04-14. | Refuted if neither count nor rate moves outside weekly variation. |
| | I18 | Qualifying submissions never became MQLs (v2 forms after the 2026-08-04 CMS migration, plus some newsletter and buyers-guide fills). | List `form_submissions` with no `mql_events.trigger_submission_id`; count by form and month. For newsletter and buyers-guide cases, test whether the same contact already had an MQL within N days. For v2 demo and contact submissions, check the contact's lifecycle stage, activity, opportunities. | Refuted if every submission without an MQL is explained by a rule. Outside X; reported separately. |
| 2. Routing | I5 | MQLs go to ADs who left (NA-02, NA-03, APAC-02; end date 2026-09-01). | Join `owner_at_mql` to `team`; flag owner whose `end_date` is on or before `mql_timestamp` + window. Worked rate flagged vs active-AD MQLs in the same weeks; flagged count by week. | Refuted if flagged MQLs are under 5% of unworked post-drop MQLs, or their rate isn't lower than control. |
| | I6 | The 2026-09-01 territory changes weren't applied to routing. | For MQLs of accounts in `territory_changes` with `effective_date` on or before the window end: compare `assigned_to` with `old_ad` and `new_ad`; compare `accounts.ad_owner` with `new_ad`. Worked rate by whether routed to old or new AD. | Refuted if no such MQL is routed to the old AD. |
| | I7 | The assigned AD isn't the account's AD (as of that date) or isn't in the contact's region. | Account AD as of MQL time = `old_ad` before `effective_date`, `new_ad` after, else `accounts.ad_owner`. Flag owner ≠ that AD, and owner region ≠ account region. Worked rate flagged vs matched, split by `routing_log.reason`. | Refuted if there is no mismatch, or flagged rate is not lower than matched. |
| | I8 | MQLs with no real owner (`SYS-QUEUE`, `#mql-unassigned`, `no_region_match`, no account) are not worked. | Flag owner role `System`, reason `no_region_match`, alert channel `#mql-unassigned`, contact with no `account_id`; cross-tab overlaps. Worked rate per flag. Who eventually changes their status (`changed_by`). | Refuted if worked rate equals normally routed MQLs. |
| | I20 | The queue grew from July because more contacts arrive without a country, and some with a country can't be placed. | MQLs from contacts with no `country` per month, by form group; routing reason by month for account-holding and no-account MQLs; queue MQLs by month flagged no country, no account, both, neither; last date a no-account MQL was routed by `contact_country` and first date one with a country went to the queue; `contacts.created_date` of no-country contacts. Hand-raiser forms vs the rest. | Refuted if fewer than half of the queue MQLs from July have no country, or the monthly count of no-country MQLs is flat from April. Output: monthly queue and no-country counts; what the queue MQLs have in common. |
| 3. Notification | I9 | Slack alerts weren't delivered (61 EMEA, from 2026-08-18). | Flag `delivered = false`. Worked rate of flagged vs delivered EMEA MQLs in the same weeks, and vs EMEA before 2026-08-18. Check every `#mql-emea` alert after 2026-08-17. EMEA's share of the drop; rate for non-EMEA regions alone. | Refuted if flagged rate is within 5 points of delivered. If non-EMEA regions show the same drop, it's not the only cause. |
| | I10 | No alert was sent (list imports). | Flag MQLs with no `notifications_log` row. Pre-check: exactly the 77 imports. Report jointly with I1. | Refuted for form MQLs (none lack an alert). |
| | I11 | Alerts were sent late and consumed the window. | Delay = `sent_at` − `mql_timestamp` (and − `assigned_at`); distribution by week and channel; share of alerts arriving after 25%, 50% and 100% of the window; worked rate by delay bucket. | Refuted if over 95% of alerts arrive within 10% of the window and delay is flat over time. |
| | I12 | The alert went to the wrong recipient or channel. | Count rows where `recipient` ≠ `owner_at_mql`, or channel ≠ `#mql-<owner region>` (`#mql-unassigned` for `SYS-QUEUE`). | Refuted if zero mismatches. |
| | I13 | `current_owner` changed after the MQL and the new owner wasn't alerted. | Count MQLs with `current_owner` ≠ `owner_at_mql`. | Refuted (pre-check: 0 of 1,107). Note: no reassignment is ever recorded, including after ADs left. |
| 4. Seller action | I14 | AD capacity: too many MQLs per AD. | Per AD per week: MQLs assigned, MQLs worked, rate; active ADs per week from `team`; MQLs per active AD, pre-drop vs post-drop; `ad_activity` rows per week by user role. | Refuted if MQLs per active AD per week did not increase from pre-drop to post-drop. |
| | I15 | MQLs on customer accounts, or accounts with an open opportunity, are handled by the AE or CSM outside the AD process. | Flag accounts with `customer_status` other than prospect, or an opportunity open at MQL time. Worked rate flagged vs prospects; share of changes made by `ae`; AE activity on the contact. | Refuted if rates match and flagged MQLs aren't AE-handled. |
| | I16 | ADs don't trust the priority label. | Weekly worked rate for P1 vs P2, and for demo, partner and contact forms separately; time to first change P1 vs P2; before vs after 2026-08-17. | Refuted if the P1 vs P2 gap stays at least 15 points in the post-drop period. |
| | I19 | Newsletter MQLs stopped being worked after 2026-06-30 for a reason not visible in routing or alerts (outside the changelog). | Newsletter MQL count, worked count and rate by week from 2026-04-01; last worked MQL (date, who, status); owner, alert channel, delivered, alert delay, source, page and campaign before vs after 2026-06-30 14:34 UTC; per-AD worked counts before and after; any status change after the cutoff and by whom; same weeks for the other form groups. | Refuted if 10% or more of newsletter MQLs after the cutoff are worked in the window, or other form groups drop equally in the same weeks. Output: cutoff date, MQLs after it, attributes that differ, and what the data cannot say. |
| 5. Status recording | I17 | The AD worked the lead but never updated the status. | For each unworked MQL: `ad_activity` rows for the contact (or account) by an AD or AE between `mql_timestamp` and window end, by type; also activity after window end. | Refuted if under 5% of unworked MQLs have in-window activity. |

### Changelog and territory events mapped to hypotheses

| Date | Event | Tested by |
|---|---|---|
| 2026-04-14 | Newsletter sends moved to new ESP | I4 |
| 2026-05-19 | Summit badge-scan list imported | I1, I10 |
| 2026-06-09 | Meta crypto glossary campaign launched | I2 (by campaign) |
| 2026-07-06 | Lead routing tool auto-convert rule | M2, S3 |
| 2026-08-03 | Paid social budget reallocated for Beacon | I2 (by campaign), I3 |
| 2026-08-04 | Website migrated to new CMS; forms rebuilt | I18 |
| 2026-08-14 | Beacon launch | I3 |
| 2026-08-18 | Slack inactive channels archived | I9 |
| 2026-06-30 | Not in the changelog: newsletter MQLs stop being worked | I19 |
| 2026-09-01 | FY27 territory changes; three ADs left | I5, I6, I7, I14 |

## Attribution: the final deliverable

### Base view

Create `eda.mql_base`, one row per MQL (1,107 rows): MQL fields; owner role, region, active flag and end date; routing reason; contact country; account id, region, `ad_owner` as of MQL time, `fit_tier`, `customer_status`; trigger form group, campaign, `product_interest`; alert channel, recipient, `sent_at`, delivered, error; window end (calendar and business); first status change (timestamp, `changed_by`, new status); worked flags (calendar and business); AD and AE activity counts inside the window; Monday-start week; period label (pre-drop, post-drop).

### Cause buckets

Each unworked MQL goes into exactly one bucket: the first one it matches, in this order (the order follows the MQL path). Buckets whose hypothesis was refuted are dropped.

1. List import (I1, I10, joint)
2. No real owner (I8)
3. Owner left before the window closed (I5)
4. Routed to the wrong AD or region (I6, I7)
5. Alert not delivered (I9)
6. Alert late (I11)
7. Customer or AE-handled account (I15)
8. Newsletter MQLs after the 2026-06-30 cutoff (I19)
9. Work logged but status not updated (I17)
10. Residual: correctly routed, alerted on time, no recorded activity, still not worked. Split the residual by I2 (form group), I3 (product), I14 (AD load), I16 (priority) as drivers.

A flag alone doesn't prove cause, because roughly 60% of MQLs go unworked even with no failure. A bucket is credited only with its excess:

`excess = n_unworked_in_bucket − n_in_bucket × control_unworked_rate`

The control is MQLs in no failure bucket, same priority and same period. If excess is zero or negative, report that bucket as no effect.

### Table A: all 1,107 MQLs

| Bucket | MQLs in bucket | Unworked in bucket | Control unworked rate | Excess unworked (attributable) | % of X |
|---|---|---|---|---|---|
| ... one row per bucket ... | | | | | |
| Not worked with no failure (X minus sum of excess) | | | | | |
| **X (total unworked)** | | | | | 100% |

Excess rows plus the "no failure" row must sum to X. Report once for the whole window and once each for pre-drop and post-drop.

### Table B: the drop from 2026-08-17

For each bucket: prevalence (share of MQLs) and worked rate in pre-drop vs post-drop; then the counterfactual post-drop worked rate if that bucket's MQLs had worked at the control rate. The difference from the actual rate is how much of the drop the bucket explains. Also report the drop not explained by any bucket.

Also report separately, outside X: submissions that never became MQLs (I18), by form, with the hand-raiser count.

### Caveats to state with the tables

- The bucket order affects the split; report the independent (non-exclusive) flag counts and the overlap matrix next to Table A.
- I1 and I10 can't be separated: every import lacks an alert.
- Attribution is by comparison with a control, not an experiment. Say "associated with", not "caused by".
- Cells with n under 20 are labeled low-n.

## Instructions for the executing session

You're writing and running SQL against `quillon` to test the hypotheses above and produce Tables A and B. Read `packet/README.md` and this file first.

### Done when

1. `eda/00_base.sql` builds `eda.mql_base`.
2. One file `eda/<ID>.sql` exists per hypothesis in this plan (M1 to M4, S1 to S7, I1 to I20; S7 is exploratory). Each opens with a comment block: ID, the hypothesis, how it can be refuted.
3. `eda/results.md` has one entry per hypothesis: verdict (Supported, Refuted, Inconclusive, Not applicable), the key numbers (n, rates, differences), the query file, and the number that would have flipped the verdict. Findings only; no narration of how you got there.
4. `eda/attribution.sql` and `eda/results.md` contain Tables A and B, filled in, with the caveats.
5. Every query's totals reconcile to 1,107 MQLs (or to 27 weeks, or 1,110 submissions) and say so; Table A's rows sum to X.
6. Any definition you had to choose (window variant, delay threshold, deduplication gap, lateness cutoffs) is recorded in `eda/results.md` with the choice and the alternative's result.

### Constraints

- Do not modify `packet/` or `db/`. Put every derived object in schema `eda` (`CREATE SCHEMA IF NOT EXISTS eda`). Rebuild the base database with `db/load.sh` if needed.
- Use `psql -d quillon`. SQL only; no Python.
- Timestamps are UTC. Weeks start Monday.
- Do not add or drop hypotheses silently. Extra cuts are allowed if labeled exploratory in `results.md`.
- Don't claim a cause beyond what Table A's comparison with a control supports.
- Resolve M1 first: it fixes the headline window definition. Then run M4, S1 to S4, then the investigation hypotheses, then the attribution.

### Verified gotchas

- Data starts 2026-04-01 but the first report week starts 2026-03-30; the last report week (2026-09-28) has only 3 days of data.
- `routing_log` has one row per MQL. `notifications_log` has one row per form MQL and none for imports.
- List imports have NULL `trigger_form_id` and `trigger_submission_id`; they have no form submission, campaign or product interest.
- `mql_status_history` first row per MQL is `old_status` NULL → `MQL`, by `marketing_automation` or `import`.
- `current_owner` never differs from `owner_at_mql`, even for ADs who left.
- `ad_activity` is sparse (379 rows); treat its absence as weak evidence.
- Foreign keys exist, so joins on the documented keys are safe.

## Open decisions

- Headline window variant: decided by M1 (default: business days).
- Alert-lateness cutoff for bucket 6: pick after I11's distribution and record it.
