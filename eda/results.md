# EDA results: why MQLs aren't worked

Data: `quillon` (UTC, Monday-start weeks). Queries in this folder; helpers in `00_helpers.sql`. Status: all done: M1 to M4, S1 to S7, I1 to I20, Tables A and B (`attribution.sql`).

## Definitions chosen

| Item | Choice | Alternative and its result |
|---|---|---|
| Headline window | V2 business: P1 = 24 calendar hours; P2 = 5 weekdays (Mon to Fri) after `mql_timestamp`, same time of day; a Saturday or Sunday MQL starts the clock Monday 00:00 (`eda.add_bdays`). Reproduces `weekly_report` in 27 of 27 weeks. X = 1,107 − 347 = 760 unworked. | V2b (P2 deadline = end of the 5th weekday after the MQL date): also 0 differing weeks, same 347. V1 calendar (P2 = 120 h): 313 worked, differs in 18 weeks, never above the report. |
| `product_interest` | Webinar submissions (298) carry the webinar date in `product_interest`, not a product. Treated as n/a (with list imports): product is known for 732 of 1,107 MQLs (Sentinel 696, Beacon 36); 375 are n/a (298 webinar, 77 import). | Not recoverable from the data; I3 compares Beacon vs Sentinel only. |
| Lateness cutoffs (S2) | Within window; late = up to 2x the window length; over 2x. | Any cutoff gives the same split: all 14 late MQLs are 8.2 to 15.3 days past the window. |
| Event windows (S3) | 4 MQL weeks before vs 4 after the event week; the event week is excluded. | Weeks without data at the edges are counted in `wks_bef` and `wks_aft`. |
| Periods | Pre-drop = MQL weeks 2026-03-30 to 2026-08-10 (20 weeks, 875 MQLs); post-drop = 2026-08-17 to 2026-09-28 (7 weeks, 232 MQLs). The control-chart limits (S3) use the 18 stable weeks 2026-03-30 to 2026-07-27. | A separate transition period (08-03 and 08-10, 57 MQLs, 29.8% worked) was dropped: with it merged into pre-drop the rate is 35.9%, against 36.3% without the merge. M3 was run on the earlier split (baseline 03-30 to 07-27, post-drop from 08-17) and was not re-run. |
| Worked | First status change off `MQL`, by anyone, any new status, at or before window end. | See M2 for AD-only and excluding `Disqualified`. |
| Alert-lateness cutoff (bucket 6) | None needed: every alert arrives 2.0 minutes after the MQL (I11), so no MQL is alerted late at any cutoff (10%, 25%, 50% or 100% of the window all give 0). | n/a |
| Duplicate-submission rule (I18) | Same contact had an MQL within 30 days before the submission. | 7 and 60 days: also 0 of 32 explained (no contact in the 32 has any earlier MQL). |
| Owner-left flag (I5) | Owner's `team.end_date` is on or before the window end (end date = first day gone). | Created on or after the end date: same 28 MQLs. |
| Active ADs per week (I14) | AD-days active in the week divided by 7 (16 ADs to 2026-08-30, 13 from 2026-09-01). | Only weeks from 2026-09-07 (13 ADs throughout): 2.29 MQLs per AD per week, against 2.51 pre-drop. |
| Open opportunity at MQL time (I15) | Account has an opportunity created on or before the MQL date with `close_date` on or after it. All 68 opportunities are in open stages, so `close_date` is read as expected close. | Contact-level opportunity before the MQL: 12 MQLs only. |
| Newsletter cutoff (I19) | MQLs created at or after 2026-06-30 14:34:34 UTC (M00639, first unworked newsletter MQL). Last worked newsletter MQL by creation time: 2026-06-30 11:45:13 (M00638). | Any cutoff from 11:46 to 14:34 gives the same 114 MQLs after it. |

## Measurement

### M1: `weekly_report` rule: Refuted

The report equals V2 (README rule) in every week. `eda/M1.sql`

| Variant | Weeks differing (of 27) | Total worked | Net vs report |
|---|---|---|---|
| Report | n/a | 347 | n/a |
| **V2 business window** | **0** | **347** | **0** |
| V2b business, date-based | 0 | 347 | 0 |
| V4 `status_today` ≠ MQL, no window | 8 | 361 | +14 (the 14 `Converted`, all outside any window) |
| V1 calendar window | 18 | 313 | −34 (never above report) |
| V5 first change by an AD | 25 | 270 | −77 |
| V5b any AD change in window | 25 | 270 | −77 |
| V3 excluding `Disqualified` | 27 | 229 | −118 |

Reconciles: 1,107 MQLs, 27 weeks, `mqls_created` equal to raw counts in all 27.
Would flip to Supported: any single week where V2 ≠ report (currently 0).
Note: of the 347 worked, 118 have no in-window change other than `Disqualified` (V3 gap), and 77 are not first-changed by an AD (V5 gap). That is a definition question, tested in M2; the report has no error here.

### M4: `mql_events` vs source tables and rules: Refuted (0 violations in 18 checks)

`eda/M4.sql`, each check over 1,107 MQLs:

- (a) `status_today` = last `new_status`: 0. Also 0 MQLs without history.
- (b) `owner_at_mql` = `routing_log.assigned_to`: 0. `current_owner` = `owner_at_mql`: 0. Exactly one routing row per MQL: 0 violations.
- (c) First history row `old_status` NULL and `new_status` `MQL`: 0. Each `old_status` = previous `new_status`: 0. Exactly one initial row per MQL: 0. Initial row timestamp = `mql_timestamp`: 0.
- (d) `mql_timestamp` = submission timestamp: 0. `contact_id` matches submission: 0. `trigger_form_id` = submission `form_id`: 0.
- (e) Priority = rule: 0.
- (f) `source = 'list_import'` iff `trigger_form_id` IS NULL: 0. `trigger_submission_id` NULL iff `trigger_form_id` NULL: 0.
- (g) No `changed_at`, `assigned_at` or `sent_at` earlier than `mql_timestamp`: 0 in each. No equal timestamps either.

Would flip to Supported: any one violation in any check.

### M2: "worked" counts AE moves and `Disqualified`: Supported

`eda/M2.sql`. Rates are pooled worked / created per period (pre-drop 875 MQLs, post-drop 232; total 1,107).

| Definition | Worked (all) | Pre-drop | Post-drop | Gap to headline (pre-drop / post-drop) | Drop, pre-drop to post-drop |
|---|---|---|---|---|---|
| Headline (V2, anyone, any status) | 347 | 35.9% | 14.2% | n/a | −21.7 pts |
| (a) AD-made change | 270 | 28.0% | 10.8% | −7.9 / −3.4 pts | −17.2 pts |
| (b) AD-made, excluding `Disqualified` | 175 | 18.2% | 6.9% | −17.7 / −7.3 pts | −11.3 pts |

- First in-window change of the 347 worked, by changed_by and new status: AD 270 (Accepted 100, Disqualified 95, Working 75); AE 77 (Accepted 30, Disqualified 23, Working 24). None by the routing tool (its 14 `Converted` changes come 15 to 22 days later).
- AE share of worked: 22% pre-drop (69 of 314), 24% post-drop (8 of 33).
- `Disqualified` is 118 of the 347 worked (34%) (AD 95 + AE 23).
- `ad_activity` rows inside the window for these MQLs' contacts: 378 of 379 total rows. Worked MQLs: 247 of 347 have at least one row (AD rows 196 MQLs, AE rows 51). Unworked MQLs: 67 of 760 have at least one row (AD 45, AE 41; some have both). Feeds I17.
- The drop exists under every definition (−21.7, −17.2, −11.3 pts), so the choice of definition changes the size of the drop and leaves it in place. Under (b) the drop is about half the headline's.

Would flip to Refuted: gaps under 2 pts in both periods. The smallest gap observed is 3.4 pts (a, post-drop); pre-drop gaps are 7.9 and 17.7.
Note: a worked MQL that was only disqualified is still handled, so the headline stays the plan's definition; (a) and (b) are sensitivity rows.

### M3: duplicate MQLs per contact: Refuted (small effect)

Run on the earlier split (baseline 03-30 to 07-27, 818 MQLs; post-drop from 08-17, 232; transition 57); not re-run on the two-period split.

`eda/M3.sql`. 1,107 MQLs from 1,080 contacts: 1,063 contacts with 1 MQL, 8 with 2, 8 with 3, 1 with 4. 27 consecutive pairs; gap min 0.1, median 10.9, max 31.8 days; 26 of 27 within 30 days, 8 within 5 days.

- None of the 27 earlier MQLs (those with a later MQL) was worked in-window; 25 are still `MQL` today.
- Dedup rule chosen: first MQL per contact opens a 30-day block, later ones inside it dropped (anchor-based). Drops 26 MQLs, all unworked (0 of 26 worked). Chain-based alternative gives identical counts and rates.

| Period | n all | Headline | n dedup | Dedup rate | Gap |
|---|---|---|---|---|---|
| Baseline | 818 | 36.3% | 815 | 36.4% | +0.1 |
| Post-drop | 232 | 14.2% | 213 | 15.5% | +1.3 |
| All | 1,107 | 31.3% | 1,081 | 32.1% | +0.8 |

Verdict basis: whole-window and baseline gaps are under 1 pt. Post-drop is 1.3 pts, just over the threshold. The 19 duplicates sit mostly in the post-drop period (232 to 213), so duplicates explain about 1.3 of the 22.1-pt drop at most. Not applied to the headline: X stays 760; the duplicates stay in Table A as MQLs.
Would flip to Supported: a whole-window gap of 1 pt or more (observed 0.8).

M3 addendum (`eda/M3_extra.sql`): 17 repeat contacts: 8 with 2 MQLs, 8 with 3, 1 with 4 (44 events, all P2, 40 newsletter or webinar and 4 gated content, all dated 2026-07-13 or later). None of the 44 was worked in-window. Only 2 contacts have an event that left `MQL` (3 events, `Converted` by the routing tool 15 to 22 days later). Dedup-gap sensitivity (chain-based, whole-window / baseline / post-drop rate): no dedup 31.3 / 36.3 / 14.2; 7 days 31.6 / 36.4 / 14.6; 14 days 31.8 / 36.4 / 15.1; 30 days (chosen) 32.1 / 36.4 / 15.5; 60 days or more 32.1 / 36.4 / 15.6.

## Scoping: how big, where, when

Scoping entries report sizes and rates over time and carry no verdicts. Periods: pre-drop = 20 weeks to 2026-08-10 (875 MQLs), post-drop = 7 weeks from 2026-08-17 (232 MQLs). X = 760 unworked: 561 pre-drop, 199 post-drop.

### The known groups (S5 and S7): sizes over time

Mutually exclusive, first match in this order (`eda/S7.sql`, view `eda.scope_groups`). Every MQL in groups 1 to 6 was unworked, so "n" is also their unworked count. A group's size is not yet its attributable share of X: that needs the control comparison in the attribution step.

| Group | Pre-drop | Post-drop | Total | % of X | When it appears |
|---|---|---|---|---|---|
| 1 List import | 77 | 0 | 77 | 10.1% | One week, 2026-05-18 |
| 2 No real owner (`SYS-QUEUE`, not import) | 49 | 31 | 80 | 10.5% | 1 to 6 a month until June, then 27 / 22 / 21 in Jul / Aug / Sep |
| 3 Owner left (inactive AD) | 0 | 28 | 28 | 3.7% | From 2026-09-01 |
| 4 Alert undelivered (all `#mql-emea`) | 0 | 61 | 61 | 8.0% | From 2026-08-18; 8 to 14 a week |
| 5 Customer account | 57 | 14 | 71 | 9.3% | Steady, 1 to 6 a week |
| 6 No account (not queue, not import) | 41 | 0 | 41 | 5.4% | Stops after June (contacts without account go to the queue from July) |
| Known groups together | 224 | 134 | 358 | 47.1% | |
| **0 Open: no known group** | **337 of 651** | **65 of 98** | **402 of 749** | **52.9%** | |

Monthly view (MQLs created / unworked): April 195 / 114, May 267 / 187, June 178 / 109, July 178 / 111, August 128 / 102, September 161 / 137. Known-group MQLs per month: 31, 105, 20, 51, 49, 102 (May is the import).

Share of unworked MQLs that sit in a known group: 40% pre-drop (224 of 561), 67% post-drop (134 of 199).

### S1: worked rate by cut, pre-drop vs post-drop

`eda/S1.sql`, 11 cuts, each reconciles to 875 and 232 MQLs. Business window; calendar-window rates are in the file. Low-n = n under 20 in either period.

| Cut (value) | Pre-drop | Post-drop | Change |
|---|---|---|---|
| All MQLs | 35.9% (875) | 14.2% (232) | −21.7 pts |
| Priority P1 | 58.3% (96) | 31.3% (16, low-n) | −27.1 |
| Priority P2 | 33.1% (779) | 13.0% (216) | −20.2 |
| Owner region EMEA | 41.7% (230) | 1.6% (62; 1 worked) | −40.1 |
| Owner region APAC / LATAM / NA | 42.5% / 31.4% / 37.4% | 24.0% / 17.2% / 25.0% | −18.5 / −14.1 / −12.4 |
| Owner `SYS-QUEUE` | 0.0% (71) | 0.0% (31) | 0 |
| Trigger form newsletter | 25.4% (209) | 0.0% (61) | −25.4 |
| Trigger form webinar | 41.8% (225) | 20.5% (73) | −21.2 |
| Trigger form gated (buyers guide / sanctions) | 39.8% / 36.4% | 15.4% / 21.4% | −24.4 / −15.0 |
| Trigger form demo v1 / contact v1 | 57.6% / 58.7% | no MQLs after the CMS migration | n/a |
| Product Sentinel | 38.5% (572) | 12.1% (124) | −26.4 |
| Product Beacon | 0 of 1 | 8.6% (35, low-n) | n/a |
| Fit tier A | 52.9% (227) | 12.5% (56) | −40.4 |
| Fit tier B / C | 42.9% / 40.3% | 19.0% / 21.9% | −23.8 / −18.4 |
| Customer status Prospect | 43.9% (643) | 16.2% (185) | −27.6 |
| Customer status Customer | 0.0% (57) | 0.0% (14) | 0 |
| Owner active AD / inactive AD | 39.1% (804) / none | 19.1% (173) / 0.0% (28) | −20.0 / n/a |

- By owner AD (n ≥ 20 in both periods): AD-EMEA-02 48.4% → 0.0% (91 → 26); AD-APAC-03 50.5% → 33.3% (97 → 21); AD-NA-04 33.1% → 40.0% (145 → 25). Other ADs are low-n.
- Campaigns: C101 (newsletter) 31.3% → 4.5% (112 → 22); C206 and C207 (webinars, post-migration) 22.0% (41) and 18.8% (32). MQLs with no campaign: 29.0% (397) → 8.1% (86).
- Countries: mostly low-n; those with n ≥ 20 in both periods are United States (39.9% → 23.1%) and Canada (28.3% → 21.4%).

### S2: late or never

`eda/S2.sql`. 1,107 MQLs: 347 within window, 14 late, 746 never changed status through the pull date (2026-10-08).

| Unworked (760) | Never | Late | Median lateness |
|---|---|---|---|
| P1 pre-drop / post-drop | 39 / 11 | 1 / 0 | 14.3 days |
| P2 pre-drop / post-drop | 509 / 187 | 12 / 1 | 13.2 / 14.0 days |
| All | 746 (98.2%) | 14 (1.8%) | 13.7 days (range 8.2 to 15.3) |

All 14 late changes are `Converted` by `lead_routing_tool`. No person changed an unworked MQL late.

### S3: timing against the changelog

`eda/S3.sql`. Weekly created sums to 1,107 over 27 weeks.

- Weekly worked rate (control-chart limits from the 18 stable weeks, 2026-03-30 to 2026-07-27, as in the plan): mean 38.4%, limits 8.4% to 68.4%. Week of 2026-09-14 (7.3%) is below the lower limit. 8 consecutive weeks below the mean complete at 2026-09-14, starting 2026-07-27. No moving-range signal. 2026-05-18 (15.3%, 124 MQLs) is inside the limits.
- Step date, best single split of MQLs created 2026-07-20 to 2026-08-31: all MQLs 2026-08-18 (35.4% → 11.6%); EMEA 2026-08-18 (56.3% of 32 → 0 of 21); NA, APAC and LATAM together 2026-08-19 (37.7% → 18.9%, weak fit).

| Event (date) | 4 weeks before | 4 weeks after | Change |
|---|---|---|---|
| ESP change (04-14) | 46.9% (64; 2 weeks of data) | 39.6% (182) | −7.3 |
| Summit import (05-19) | 39.6% (182) | 41.0% (173) | +1.5 |
| Meta glossary campaign (06-09) | 31.9% (260) | 37.3% (153) | +5.3 |
| Routing auto-convert rule (07-06) | 36.0% (161) | 35.4% (144) | −0.6 |
| Paid social realloc (08-03) and CMS migration (08-04) | 39.0% (154) | 18.1% (127) | −20.9 (same window, not separable) |
| Beacon launch (08-14) | 35.4% (144) | 14.3% (140) | −21.1 |
| Slack channels archived (08-18) | 35.2% (128) | 13.1% (153) | −22.1 |
| Territory changes (09-01) | 21.0% (119) | 15.7% (134) | −5.3 (before-window already post-drop) |

By region, 08-18 window: EMEA 54.8% → 0.0%, NA 51.3% → 24.2%, APAC 28.6% → 20.6%, LATAM 13.3% → 20.8%. The four changes up to 07-06 show no step overall. A step is hidden inside them though: S7 shows newsletter MQLs stop being worked after 2026-06-30, before the overall step.

### S4: what makes up the drop in worked MQLs per week

`eda/S4.sql`, `eda/S7.sql`. Worked per week: 15.7 → 4.7 (−11.0, −70%). MQLs created per week: 43.8 → 33.1 (−24%); form MQLs only: 39.9 → 33.1 (−17%). All 314 pre-drop worked MQLs and all 33 post-drop worked MQLs are in the open group, because no known group has any worked MQL.

| Piece of the −11.0 worked per week | Per week | Share |
|---|---|---|
| Fewer form MQLs created (39.9 → 33.1, at the open-group pre-drop rate 48.2%) | −3.3 | 30% |
| More MQLs falling in known groups (7.4 → 19.1 a week, excluding imports; same rate) | −5.7 | 52% |
| Lower worked rate inside the open group (48.2% → 33.7%) | −2.0 | 18% |

The three pieces add to −11.0. The import week (77 MQLs, 3.9 a week pre-drop) is excluded from the first two so the one-off does not count as a drop.

### S5: group worked rates

See the known-group table above. Worked rates: every group 1 to 6 is 0%; the open group is 46.3% overall (pre-drop 48.2%, post-drop 33.7%). Overlaps among the eight raw flags: `SYS-QUEUE` = `no_region_match` (102 MQLs); the 77 imports = the 77 without an alert, 22 of them also queue and no account, 52 no account. Inactive-AD (28), undelivered (61) and customer (71) MQLs overlap nothing else. All 28 inactive-AD MQLs are on or after the owners' end date (2026-09-01); all 61 `#mql-emea` alerts from 2026-08-18 were undelivered, and no `#mql-emea` alert after 2026-08-17 was delivered.
Exploratory: `Former Customer` accounts (69 MQLs) are worked at 50.7% (pre-drop 58.2%, post-drop 21.4%); of the 71 `Customer` MQLs, 6 changed status at all, all `Converted` by the tool, none in window.

### S6: pipeline from worked vs unworked MQLs

`eda/S6.sql`. Opportunities table: 68 rows; 55 created on or after an MQL date (26 linked to worked MQLs, 29 to unworked), so the precondition (10 each) is met.

| Group | MQLs | With ≥1 opportunity | Rate | New business only |
|---|---|---|---|---|
| Worked | 347 | 26 | 7.5% | 7.5% |
| Unworked | 760 | 29 | 3.8% | 2.2% |
| Worked P1 / unworked P1 | 61 / 51 | 5 / 3 | 8.2% / 5.9% (low-n) | 8.2% / 5.9% |
| Worked P2 / unworked P2 | 286 / 709 | 21 / 26 | 7.3% / 3.7% | 7.3% / 2.0% |
| Unworked outside the known groups | 402 | 17 | 4.2% | n/a |

Median days from MQL to opportunity: 15 worked, 18 unworked. No worked MQL has an opportunity created before its first status change. All 12 Renewal and Expansion opportunities sit in the unworked group. Limits: 26 and 29 opportunities; the table holds open and recently closed opportunities only; being worked may be what creates the opportunity.

### S7 (exploratory, added by me): the open group, 402 unworked MQLs outside any known group

`eda/S7.sql`. Open group = 749 MQLs, 46.3% worked. It holds 52.9% of X and all 347 worked MQLs.

**1. Newsletter MQLs stopped being worked after 2026-06-30.**

- 270 newsletter MQLs in all. Worked per month in the open group: April 15, May 23, June 15, July 0, August 0, September 0.
- Last worked newsletter MQL: 2026-06-30 11:45 UTC. The 114 newsletter MQLs after it (any group): 0 worked. Other open-group forms after 2026-07-06: gated 41 of 70, hand-raiser 34 of 41, webinar 35 of 65.
- 141 of the 402 open unworked MQLs are newsletter (103 pre-drop, 38 post-drop).
- This starts five weeks before the overall step, and no changelog entry carries that date (closest: 2026-07-06 routing auto-convert rule). The overall weekly rate stayed inside its limits through July; newsletter is 270 of the 1,107 MQLs (24%).
- Of the 114 newsletter MQLs after the cutoff, only 5 ever changed status (4 from July, 1 from August), all `Converted` by the tool, outside the window.

**2. The rest of the open group did not drop.**

- Open group excluding newsletter: 52.7% worked pre-drop (495 MQLs), 55.0% post-drop (60 MQLs). Hand-raisers 60.1% → 83.3% (6, low-n), gated 49.7% → 50.0%, webinar 50.0% → 53.6%.
- Seniority and fit-tier drops inside the open group (IC 42.6% → 18.2%, Manager 41.4% → 24.3%; Director 55.6% → 76.9%) follow newsletter's mix: 72 of 76 July to September newsletter MQLs in the open group are IC or Manager.
- By region inside the open group: APAC 52.3% → 32.4% (37), LATAM 38.1% → 20.0% (25), NA 47.1% → 42.9% (35); EMEA has 1 post-drop MQL here.

**3. What remains: 261 open unworked MQLs that are not newsletter.** That is the normal "not worked even though nothing is wrong" level: 555 non-newsletter open MQLs, 294 worked (53%), so about 47% are not worked in the ordinary flow.

- Differences visible pre-drop: P1 59.6% vs P2 46.3%; fit tier A 57.1%, B 48.9%, C 46.3%, D 20.5%, unscored 25.0%; AD-APAC-01 14.3% (7 MQLs), AD-LATAM-03 28.9% (38).
- Open MQLs held by the same owner in the previous 7 days: 4.6 for unworked vs 4.9 for worked pre-drop (2.4 vs 2.8 post-drop). Load does not separate worked from unworked.
- Seller activity logged inside the window: 57 of 337 unworked (17%) vs 223 of 314 worked (71%) pre-drop. The activity table is sparse, so this does not show work that went unrecorded.

**4. Known-group changes that began before the step.**

- The queue grew from 1 to 6 MQLs a month (April to June) to 27 / 22 / 21 (July to September). Of the 70 non-import queue MQLs from July: 53 have no country (10 of 10 in April to June), 40 have no account, 5 have both. MQLs from contacts with no country rose from about 3 a month (April to June) to 16 to 20 a month, in gated, webinar and newsletter forms (hand-raiser forms: 1 in July to September). A further 17 queue MQLs have a country but could not be placed: the last no-account MQL routed by country is 2026-07-09, and every no-account MQL with a country from 2026-07-15 (12 of 12) went to the queue with `no_region_match`; account-holding MQLs with `no_region_match` rose from 1 or 2 a month to about 10 a month. None of the 80 queue MQLs ever changed status, and none was reassigned. Cause not visible in the data.

## Investigation: why aren't they worked?

Periods and window as above (X = 760 unworked: 561 pre-drop, 199 post-drop). "Same weeks" means the MQL weeks the flagged MQLs fall in. Cells with n under 20 are marked low-n. Verdicts follow each hypothesis's own refutation rule in `EDA-plan.md`.

### Verdicts at a glance

| ID | Step | Hypothesis | Verdict | MQLs flagged | Flagged worked rate | Comparison |
|---|---|---|---|---|---|---|
| I1 | Creation | Badge-scan import floods the queue | Open (split) | 77 | 0.0% | Form MQLs same week 40.4% |
| I2 | Creation | Low-intent forms worked less | Supported | 949 (non-hand-raisers) | 19.6% to 36.6% by group | Hand-raisers 55.7% |
| I3 | Creation | Beacon MQLs not prioritized | Refuted (low-n) | 36 | 8.3% | Sentinel since launch 12.1% |
| I4 | Creation | ESP change altered newsletter MQLs | Inconclusive | 52 after | 28.8% | 38.5% before (13 MQLs) |
| I18 | Creation | Submissions never became MQLs | Supported | 80 submissions | n/a | 48 hand-raisers, outside X |
| I5 | Routing | MQLs go to ADs who left | Supported | 28 | 0.0% | Active-AD control 39.7% (clean) |
| I6 | Routing | Territory changes not applied to routing | Supported | 28 of 28 | 0.0% | 0 routed to the new AD |
| I7 | Routing | Assigned AD not the account's AD or region | Supported | 28 | 0.0% | Matched 38.3% |
| I8 | Routing | No real owner, not worked | Supported | 139 | 0.0% | Normally routed 37.2% |
| I20 | Routing | Queue grew from July (no country, can't place) | Supported | 70 queue MQLs from July | 0.0% | Other MQLs same months 29.5% |
| I9 | Notification | Slack alerts not delivered (EMEA) | Supported | 61 | 0.0% | EMEA before 2026-08-18 44.3% |
| I10 | Notification | No alert sent (list imports) | Open (joint with I1) | 77 | 0.0% | Form MQLs: 0 lack an alert |
| I11 | Notification | Alerts sent late | Refuted | 0 | n/a | Every alert at 2.0 minutes |
| I12 | Notification | Wrong recipient or channel | Refuted | 0 | n/a | 0 of 1,030 mismatched |
| I13 | Notification | Owner changed after the MQL | Refuted | 0 | n/a | 0 of 1,107 |
| I14 | Seller action | AD capacity | Refuted | n/a | n/a | MQLs per AD per week 2.51 to 2.09 |
| I15 | Seller action | Customer accounts handled outside AD process | Supported (association only) | 71 Customer | 0.0% | Prospects 37.7% |
| I16 | Seller action | ADs don't trust priority | Refuted (low-n) | n/a | P1 31.3% post-drop | P2 13.0%, gap 18.3 pts |
| I19 | Seller action | Newsletter MQLs stopped being worked | Supported | 114 | 0.0% | 34.0% before the cutoff |
| I17 | Status recording | Worked but status never updated | Supported (weak) | 67 | n/a | 8.8% of unworked have in-window activity |

Open decisions before the attribution (need your call, see the end of this section): how to treat I1 and I10 (imports), and what the bucket order does with the overlap of I5, I6 and I7.

### I1 and I10 (joint): list import and missing alert: Open (split)

`eda/I1.sql`, `eda/I10.sql`. Reconciles to 1,107 MQLs (77 imports + 1,030 form).

- All 77 imports are one batch on 2026-05-19 (the Summit badge scan), all P2, 0 worked. 22 went to `SYS-QUEUE` (no account, no country), 30 have a country and no account, 25 have account and country.
- Same week (2026-05-18): imports 0 of 77, form MQLs 19 of 47 (40.4%). The week's reported 15.3% becomes 40.4% without imports.
- Pre-drop excluding imports: 39.3% (798 MQLs), against 35.9% with them (875). Post-drop: 14.2% (232), no imports in it. The step is 21.7 pts with imports and 25.1 pts without: the import hides part of the drop and cannot explain it.
- I10: all 77 imports have no alert and 0 of 1,030 form MQLs lack one; one alert per form MQL.

Verdict: the plan's rule ("refuted if the rate is within 5 pts, or the step is unchanged without imports") is met on the second test, so as a cause of the drop it is Refuted. As a cause of unworked MQLs it is Supported: 77 of 77 unworked, 10.1% of X. The two readings differ, so the verdict stays open until you decide (see Open decisions).
Would flip (drop reading): the step shrinking when imports are removed (observed: it grows by 3.4 pts). Would flip I10 to Refuted for imports: any import with an alert (observed 0 of 77).

### I2: low-intent forms are worked less: Supported

`eda/I2.sql`. 1,107 MQLs over 5 groups; periods reconcile to 875 and 232.

| Form group | MQLs | All periods | Pre-drop | Post-drop | Share pre → post |
|---|---|---|---|---|---|
| Hand-raiser (demo, partner, contact) | 158 | 55.7% | 58.5% (142) | 31.3% (16, low-n) | 16.2% → 6.9% |
| Webinar | 298 | 36.6% | 41.8% (225) | 20.5% (73) | 25.7% → 31.5% |
| Gated | 304 | 31.9% | 37.8% (222) | 15.9% (82) | 25.4% → 35.3% |
| Newsletter | 270 | 19.6% | 25.4% (209) | 0.0% (61) | 23.9% → 26.3% |
| List import | 77 | 0.0% | 0.0% (77) | none | 8.8% → 0% |

- Hand-raisers lead the other groups by 19 to 36 pts, and their share of MQLs fell by more than half (the v2 demo and contact forms produce no MQLs, I18).
- Campaigns (n ≥ 20): C101 newsletter 31.3% → 4.5%; C206 and C207 webinars 22.0% and 18.8% post-drop; no-campaign MQLs 29.0% → 8.1%. C401 and C402 (paid social) post-drop n = 11 and 9, low-n.
Would flip to Refuted: all groups within 5 pts and no mix change (observed gap 36.1 pts between hand-raiser and newsletter; mix shift of 9.3 pts for hand-raisers).

### I3: Beacon MQLs fall outside what ADs prioritize: Refuted (low-n)

`eda/I3.sql`. Flag `product_interest = 'Beacon'` or `frm_gated_beacon_brief`: 36 MQLs (35 post-drop, 1 pre-drop). Reconciles: Beacon 36 + Sentinel 696 + n/a 375 = 1,107.

- Since launch (2026-08-14): Beacon 3 of 36 (8.3%), Sentinel 15 of 124 (12.1%). Gap 3.8 pts.
- Within gated form MQLs since launch: Beacon 3 of 31 (9.7%), Sentinel 10 of 52 (19.2%). Newsletter: 0 of 5 and 0 of 56. Excluding EMEA, queue and departed owners: Beacon 3 of 17 (17.6%), Sentinel 15 of 65 (23.1%), gap 5.5 pts, low-n.
- Beacon's share of weekly MQLs rose from 5.9% (week of 2026-08-10) to 33.3% (last two weeks). By owner region: EMEA 13 (0 worked), APAC 6, NA 8, LATAM 5, queue 4.
Would flip to Supported: a gap of 5 pts or more in the plan's comparison (observed 3.8; the within-gated and cleaned comparisons reach 9.5 and 5.5 pts but on 17 to 52 MQLs).

### I4: ESP change altered newsletter MQLs: Inconclusive

`eda/I4.sql`. Data starts 2026-04-01, so only about 10 days precede the 2026-04-14 change.

- Newsletter MQLs per day: 1.30 before (13 in 10 days), 1.93 after (52 in 27 days, to 2026-05-11). Weekly counts: 6 and 7 in the two full weeks before, 15, 13, 17, 17 after. Weekly mean over 2026-04-06 to 2026-06-29: 12.2 (standard deviation 4.0).
- Worked rate: 38.5% (5 of 13) before, 28.8% (15 of 52) after; weekly rate standard deviation 12.4 pts. Source, page and campaign mix are unchanged apart from C101 (38% of newsletter MQLs before, 31% after).
- The count rose, the rate did not move beyond weekly variation, and two weeks of baseline cannot separate a level change from a start-up pattern.
Would flip: a pre-period of at least 4 weeks (not in the data).

### I18: submissions that never became MQLs: Supported (outside X)

`eda/I18.sql`. Reconciles: 1,110 submissions = 1,030 that triggered an MQL + 80 that did not; the 77 imports have no submission. No submission triggers more than one MQL.

| Form | Submissions | No MQL | Dates | Explained by a rule? |
|---|---|---|---|---|
| `frm_demo_v2` (hand-raiser) | 28 | 28 | 2026-08-06 to 09-28 | No |
| `frm_contact_v2` (hand-raiser) | 20 | 20 | 2026-08-05 to 09-24 | No |
| `frm_newsletter` | 290 | 20 | 2026-07-13 to 09-30 | No (see below) |
| `frm_gated_buyers_guide` | 141 | 12 | 2026-07-16 to 09-29 | No (see below) |

- v2 demo and contact: 100% of 48 submissions have no MQL, ever. Each is from a different contact, all `Lead`, all with account and country, none with seller activity or an opportunity. The v1 forms stopped on 2026-07-29 and 2026-07-31. Hand-raiser submissions per month stayed at 30 to 41; the share that became MQLs fell from 100% to 28% in August and 29% in September. The 28 demo submissions would have been P1, the 20 contact submissions P2.
- Newsletter and buyers-guide (32): none had an earlier MQL (so a repeat-contact rule explains none, at 7, 30 or 60 days). 16 newsletter and 1 buyers-guide MQLs do have an MQL of the same contact in the 30 days before, so no such rule operates. All 32 are consumer-email contacts with no account or title, created 2026-07-01 (a batch). Not a rule: 35 of 67 consumer-email newsletter and buyers-guide submissions did become MQLs, and 71 MQLs are from consumer-email contacts. 32 of the 37 submissions from that 2026-07-01 batch have no MQL.
Would flip to Refuted: every non-MQL submission matching a rule (observed 80 of 80 unexplained by any rule in the data).

### I5: MQLs go to ADs who left: Supported

`eda/I5.sql`. Flag: owner's `end_date` on or before the window end. 28 MQLs: AD-NA-02 10, AD-NA-03 10, AD-APAC-02 8; all created 2026-09-01 to 09-30 (on or after the end date). None of the three ADs owned any MQL before 2026-09-01.

- Worked 0 of 28. All 28 alerts delivered (`#mql-na` 20, `#mql-apac` 8); none ever changed status.
- Control, same weeks (2026-08-31 to 09-28): active ADs 25 of 121 (20.7%, includes other failures); clean active ADs (delivered alert, not queue, not Customer) 25 of 63 (39.7%).
- Share of unworked post-drop MQLs: 28 of 199 (14.1%). Flagged per week: 5, 6, 6, 7, 4.
Would flip to Refuted: under 5% of unworked post-drop MQLs (observed 14.1%) or a flagged rate not below control (observed 0.0% against 20.7% and 39.7%).
Note: the same 28 MQLs are flagged by I6 and I7.

### I6: territory changes not applied to routing: Supported

`eda/I6.sql`. 30 accounts in `territory_changes`; 28 MQLs on them, all created on or after 2026-09-01.

- `accounts.ad_owner` equals `new_ad` for 30 of 30 accounts.
- Routed to the old AD: 28 of 28 (`routing_log.reason = territory_table`); routed to the new AD: 0. Worked 0 of 28.
- These accounts have no MQLs before 2026-09-01 in the data; the 28 are all of their MQLs.
Would flip to Refuted: any MQL routed to the new AD (observed 0).

### I7: assigned AD is not the account's AD or region: Supported

`eda/I7.sql`. 1,107 MQLs = 139 no account + 34 account with queue owner + 934 account with AD owner.

- Of the 934: 906 match the account's AD as of the MQL date; 28 do not (the same 28 as I5 and I6). 0 mismatches on region (owner region equals account region in all 934).
- Worked rate: mismatched 0.0% (28); matched 19.1% post-drop (173) and 42.8% pre-drop (733).
- The 34 account MQLs in the queue are accounts with no `ad_owner` (reason `no_region_match`); 0 worked. The 71 no-account MQLs routed to a real AD went by `contact_country`; 0 worked.
Would flip to Refuted: zero mismatches (observed 28).

### I8: MQLs with no real owner are not worked: Supported

`eda/I8.sql`. 1,107 MQLs.

| Flag | MQLs | Worked |
|---|---|---|
| Owner `SYS-QUEUE` (= reason `no_region_match`) | 102 | 0 |
| Alert `#mql-unassigned` | 80 | 0 |
| No account | 139 | 0 |
| Normally routed (none of the flags) | 934 | 347 (37.2%) |

- Overlaps: the 80 `#mql-unassigned` MQLs are the queue MQLs that are not imports (46 no account, 34 with account); the 22 queue imports have no alert. No-account MQLs: 68 in the queue + 71 routed by country to a real AD; both groups 0 worked.
- From 2026-07-01, form MQLs: queue 0 of 70, normally routed 117 of 397 (29.5%).
- Nobody ever changes these statuses: 0 of the 102 queue MQLs and 0 of the 71 no-account, real-owner MQLs changed status at any time through the pull date. No seller activity logged in-window on the queue MQLs.
Would flip to Refuted: a queue worked rate near the normal one (observed 0.0% against 37.2%).

### I20: the queue grew from July: Supported

`eda/I20.sql`. Queue MQLs (non-import) per month: April 6, May 3, June 1, July 27, August 22, September 21.

- 53 of the 70 queue MQLs from July (75.7%) have no country; the other 17 have a country but no region match (12 without an account, 5 with one).
- Every MQL from July without a country went to the queue (53 of 53); with a country, 17 of 414 (4.1%). No-country MQLs from non-imports: 6, 3, 1 in April to June, then 20, 16, 17 in July to September (gated, webinar and newsletter; 1 hand-raiser from July).
- The last no-account MQL routed by `contact_country` is 2026-07-09; the first one with a country sent to the queue is 2026-07-15, and 12 of 12 after that went to the queue. Account-holding MQLs with `no_region_match` rose from 1 or 2 a month to 11, 10, 9.
- Contacts without a country were not newly arriving: 35 non-import contacts created without country in March to May, 28 in July to September. What changed is that they started producing MQLs: 25 of the 53 July-to-September cases are contacts created in March (4 MQLs in April to June, 8 to 9 a month after).
- Side query (exploratory, `eda/I20.sql`): those 25 belong to 6 prospect accounts (4 tier B, 2 tier A) with no `ad_owner` and no region; they are the only accounts without an AD. Their 34 contacts (22 + 12) each submitted one form and became one MQL, all routed to the queue (`no_region_match`): 4 in April to June, 30 from July (5 of the 34 have a country). Every other account has an AD and its MQLs always route by `territory_table` (934 of 934), with or without a contact country. So the 80 non-import queue MQLs come from: contacts of the 6 accounts without an AD (34), contacts without an account and without a country (34: 28 from July, all created July to September, and 6 in April to June), and contacts without an account but with a country that could not be placed after 2026-07-09 (12). Oddities: 29 of the 35 older no-country contacts share `created_date` 2026-03-01 (a batch date); none submitted more than one form; 10 of the 35 submitted before July. The data cannot say why these accounts have no AD or why their contacts began submitting in July.
Would flip to Refuted: fewer than half the July queue MQLs without a country (observed 75.7%) or a flat monthly count of no-country MQLs (observed 3 to 20).
Limit: the routing rule that sends no-country and unmatched MQLs to the queue is not in the data.

### I9: Slack alerts not delivered: Supported (not the only cause)

`eda/I9.sql`. Reconciles to 1,030 alerts.

- 61 undelivered, all `#mql-emea`, `channel_not_found`, MQLs created 2026-08-18 to 09-30. Every `#mql-emea` alert from 2026-08-18 failed (61 of 61); the last delivered one is 2026-08-17 14:19 UTC, the first failure 2026-08-18 08:32.
- Worked: flagged 0 of 61, never changed status. EMEA-channel MQLs before 2026-08-18: 97 of 219 (44.3%). Same weeks (created on or after 2026-08-18): other regions delivered 32 of 138 (23.2%); 32 of 96 (33.3%) excluding inactive owners and customers.
- EMEA owner region by week: worked 9, 2, 2, 4 in the four weeks before 2026-08-17, then 1, 0, 0, 0, 0, 0, 0.
- Non-EMEA regions alone: 38.0% (574) pre-drop to 23.0% (139) post-drop, so the drop is not only EMEA. Excluding newsletter, inactive owners and customers, non-EMEA is 50.3% (352) to 54.2% (59): the non-EMEA drop disappears once the other known groups are removed.
- If EMEA's post-drop MQLs had worked at EMEA's pre-drop rate (41.7%), the post-drop rate would be 24.9%, against the actual 14.2%.
Would flip to Refuted: a flagged rate within 5 pts of delivered (observed 0.0% against 23.2% to 44.3%).

### I11: alerts sent late: Refuted

`eda/I11.sql`. All 1,030 alerts are sent 2.0 minutes after `mql_timestamp` (1.3 minutes after assignment), in every week, channel, priority and period. 0 arrive after 10% of the window. Worked rate by delay bucket: one bucket only.
Would flip to Supported: more than 5% of alerts after 10% of the window (observed 0%).
Bucket 6 (alert late) is empty.

### I12: wrong recipient or channel: Refuted

`eda/I12.sql`. 0 recipient mismatches and 0 channel mismatches in 1,030 alerts; channel matches the owner's region in every row; no orphan rows.
Would flip to Supported: any mismatch.

### I13: current_owner changed after the MQL: Refuted

`eda/I13.sql`. 0 of 1,107 have `current_owner` different from `owner_at_mql`. One routing row per MQL, all `routing_rule`. The 28 MQLs owned by departed ADs are still owned by them.
Would flip to Supported: any one MQL with a different current owner.

### I14: AD capacity: Refuted

`eda/I14.sql`. 1,005 AD-owned MQLs (1,107 − 102 queue).

| | Pre-drop (20 weeks) | Post-drop (7 weeks) |
|---|---|---|
| Active ADs (average) | 16.0 | 13.9 (16 to 2026-08-30, 13 after) |
| AD-owned MQLs per week | 40.2 | 28.7 |
| MQLs per active AD per week | 2.51 (2.34 without imports) | 2.09 (2.29 from 2026-09-07, 13 ADs) |
| Worked per active AD per week | 0.98 | 0.34 |
| Busiest AD, one week | 18 (mean 3.71) | 7 (mean 2.36) |
| `ad_activity` rows per week | AD 11.8, AE 4.9 | AD 3.3, AE 2.3 |

Load per AD fell. Would flip to Supported: post-drop load above pre-drop (observed 2.09 and 2.29 against 2.51).

### I15: customer accounts handled outside the AD process: Supported (association only)

`eda/I15.sql`. 1,107 = 828 Prospect + 71 Customer + 69 Former Customer + 139 no account.

| Group | MQLs | Worked | Rate |
|---|---|---|---|
| Customer | 71 | 0 | 0.0% (pre-drop 57, post-drop 14) |
| Former Customer | 69 | 35 | 50.7% |
| Prospect | 828 | 312 | 37.7% |
| Prospect with an open opportunity at MQL time | 81 | 37 | 45.7% (without: 36.8%) |

- Customer MQLs are not worked, but nothing shows the AE or CSM doing it instead: 0 status changes in-window, 0 AD or AE activity rows in-window, 6 changed later by the routing tool only. All 71 are owned by an AD.
- Former customers and accounts with an open opportunity are worked at or above the prospect rate, so those parts are not supported. AE share of first in-window changes: 6 of 35 (Former Customer), 71 of 312 (Prospect), always the account's own AE.
Would flip to Refuted: Customer rate within the Prospect rate and no AE handling (observed 0.0% against 37.7%). The "handled by AE or CSM" mechanism is not supported by the data.

### I16: ADs don't trust the priority label: Refuted (low-n)

`eda/I16.sql`. P1 112, P2 995.

| | P1 | P2 | Gap |
|---|---|---|---|
| Pre-drop | 58.3% (96) | 33.1% (779) | 25.2 pts |
| Post-drop | 31.3% (16, low-n) | 13.0% (216) | 18.3 pts |
| Post-drop, clean (real owner, delivered alert, active AD) | 71.4% (7, low-n) | 26.7% (105) | 44.8 pts |

- Post-drop P1 is partner requests only (the v2 demo form creates no MQLs): 5 of 16 worked; 9 of the 11 not worked have a failure (4 undelivered EMEA alerts, 2 queue, 3 departed-AD owners); 2 have none. Weekly P1 counts are 0 to 4.
- Median time to first change: P1 10.6 hours (post-drop, n = 5), P2 65.2 hours; pre-drop 10.7 and 68.4. P1 gets acted on at the same speed as before, about 44% of its window.
Would flip to Supported: gap under 15 pts post-drop (observed 18.3).

### I19: newsletter MQLs stopped being worked: Supported

`eda/I19.sql`. 270 newsletter MQLs. Cutoff 2026-06-30 14:34:34 UTC (M00639); the last worked newsletter MQL was created 2026-06-30 11:45 UTC (M00638); the latest change on any worked newsletter MQL is 2026-07-05.

- Before the cutoff 53 of 156 worked (34.0%); after it 0 of 114. Weekly: 0 worked in every one of the 13 weeks from 2026-07-06 (2 to 13 MQLs a week), against 15% to 59% before.
- Other form groups in the same weeks: gated 38.2% → 26.3%, webinar 44.8% → 26.7%, hand-raiser 50.0% → 65.0% (pre vs post cutoff); none goes to zero.
- Attributes before vs after: AD-owned 156 of 156 vs 99 of 114 (15 queue, 4 departed AD owners); alert delay 2.0 minutes both; undelivered 0 vs 7 (EMEA); source and page mix the same (organic search, direct, email; all `/newsletter`); campaign C101 32% vs 27%. Owner region mix is similar (LATAM 18% before, 25% after). P1: none either side.
- Every one of the 16 ADs with newsletter MQLs after the cutoff worked 0 of them, while the same ADs kept working other forms (for example AD-NA-04 28 of 57, AD-NA-01 19 of 26).
- Status changes on the 114: 5, all `Converted` by the routing tool 15.2 to 22.2 days later. In-window seller activity on newsletter contacts: 42 of 156 before, 1 of 114 after.
- Changes by month: AD or AE changes on newsletter MQLs last occur in July (3 changes, all on MQLs created before the cutoff, in the first days of July).
- The data cannot say why: no changelog entry, routing or alert difference, and no reason codes exist. The routing tool's auto-convert rule (2026-07-06) acts on stale leads weeks later and does not match this date.
Would flip to Refuted: 10% or more of post-cutoff newsletter MQLs worked in the window (observed 0 of 114), or other groups falling to zero too (observed gated 26.3%, webinar 26.7%).

### I17: worked but status not updated: Supported (weak)

`eda/I17.sql`. Reconciles to X = 760.

- Unworked MQLs with seller activity on the contact inside the window: 67 of 760 (8.8%): 57 of 561 pre-drop (10.2%), 10 of 199 post-drop (5.0%). Adding activity on any contact of the account: 111 (14.6%).
- Activity by owner or others: 45 by the MQL's owner, 41 by another seller (some both). Types: AD 16 calls, 37 emails, 13 meetings; AE 17 calls, 31 emails, 17 meetings.
- None of the 67 ever changed status and none has activity after the window. Of worked MQLs, 71.2% have in-window activity, so activity is a good marker of work where it exists.
- The 67 are prospects and former customers owned by ADs: gated 26, webinar 23, hand-raiser 12, newsletter 6. 0 are customers, queue or imports.
Would flip to Refuted: under 5% of unworked MQLs with in-window activity (observed 8.8%; post-drop alone is 5.0%, right at the threshold). The table has 379 rows, so the true share of unrecorded work is unknown.

### Decisions applied to the attribution

- Imports stay as bucket 1: the goal covers every reason an MQL was left unworked, beyond the drop. Table B shows them with no post-drop effect.
- Work logged but status not updated (I17) is a failure bucket (bucket 9), so it is out of the control.
- I5, I6 and I7 flag the same 28 MQLs; first-match puts them in bucket 3 and bucket 4 is empty. I6 is the cause (the routing table kept the old territory owners), I5 is the effect, I7 is the detection.
- I11 (late alerts) is refuted, so bucket 6 is empty. I12, I13, I14 and I16 are refuted and have no bucket; I14 and I16 appear as residual drivers.
- Bucket 7 flags `Customer` accounts only (I15); Former Customer and open-opportunity accounts are worked at or above the prospect rate.
- Bucket 2 flags a queue owner or a contact without an account (the I8 flags); imports go to bucket 1 first.
- Bucket 9 is defined on unworked MQLs: an unworked MQL with seller activity logged in its window (the plan puts each unworked MQL in one bucket).

## Attribution: Tables A and B

`eda/attribution.sql` builds `eda.mql_attr` (flags and bucket per MQL, 1,107 rows) and prints every table below. Table A has one table per period, pre-drop and post-drop; Table B explains the drop between them.

Method: each MQL goes to the first matching bucket in path order. Control = MQLs in no failure bucket (bucket 10: 606 MQLs, the 347 worked ones plus 259 unworked), same priority and period. Control unworked rates: pre-drop P1 34.9% (86 MQLs), P2 45.1% (470); post-drop P1 0.0% (5 MQLs, low-n), P2 37.8% (45). Excess = unworked in bucket − MQLs in bucket × control rate, per priority × period cell, summed; a bucket with excess at or below 0 counts as no effect. Reconciles: 1,107 MQLs, X = 760 (561 pre-drop, 199 post-drop); no worked MQL sits in buckets 1 to 9.

### Table A, pre-drop: MQL weeks 2026-03-30 to 2026-08-10 (875 MQLs, X = 561)

| Bucket | MQLs in bucket | Unworked in bucket | Control unworked rate | Excess unworked (attributable) | % of X |
|---|---|---|---|---|---|
| 1 List import (I1, I10) | 77 | 77 | 45.1% | 42.3 | 7.5% |
| 2 No real owner (I8) | 90 | 90 | 45.0% | 49.5 | 8.8% |
| 3 Owner left (I5) | 0 | 0 | n/a | 0 | 0% |
| 4 Wrong AD or region (I6, I7) | 0 | 0 | n/a | 0 | 0% |
| 5 Alert not delivered (I9) | 0 | 0 | n/a | 0 | 0% |
| 6 Alert late (I11) | 0 | 0 | n/a | 0 | 0% |
| 7 Customer account (I15) | 57 | 57 | 44.9% | 31.4 | 5.6% |
| 8 Newsletter after 2026-06-30 (I19) | 39 | 39 | 45.1% | 21.4 | 3.8% |
| 9 Work logged, status not updated (I17) | 56 | 56 | 43.6% | 31.6 | 5.6% |
| **Attributed to a failure** | | | | **176.1** | **31.4%** |
| Not worked with no failure (X minus excess) | | | | 384.9 | 68.6% |
| **X (total unworked)** | | | | **561** | **100%** |

### Table A, post-drop: MQL weeks 2026-08-17 to 2026-09-28 (232 MQLs, X = 199)

| Bucket | MQLs in bucket | Unworked in bucket | Control unworked rate | Excess unworked (attributable) | % of X |
|---|---|---|---|---|---|
| 1 List import (I1, I10) | 0 | 0 | n/a | 0 | 0% |
| 2 No real owner (I8) | 31 | 31 | 35.3% | 20.0 | 10.1% |
| 3 Owner left (I5; same 28 as I6, I7) | 28 | 28 | 33.7% | 18.6 | 9.3% |
| 4 Wrong AD or region (I6, I7) | 0 (28 flagged, all in 3) | 0 | n/a | 0 | 0% |
| 5 Alert not delivered (I9) | 61 | 61 | 35.3% | 39.5 | 19.8% |
| 6 Alert late (I11) | 0 | 0 | n/a | 0 | 0% |
| 7 Customer account (I15) | 14 | 14 | 35.1% | 9.1 | 4.6% |
| 8 Newsletter after 2026-06-30 (I19) | 38 | 38 | 37.8% | 23.6 | 11.9% |
| 9 Work logged, status not updated (I17) | 10 | 10 | 34.0% | 6.6 | 3.3% |
| **Attributed to a failure** | | | | **117.4** | **59.0%** |
| Not worked with no failure (X minus excess) | | | | 81.6 | 41.0% |
| **X (total unworked)** | | | | **199** | **100%** |

Control row (bucket 10, not a failure): pre-drop 556 MQLs, 242 unworked; post-drop 50 MQLs, 17 unworked (low-n).

Whole window (the two periods added, X = 760): excess by bucket 1 42.3, 2 69.6, 3 18.6, 5 39.5, 7 40.5, 8 45.1, 9 38.2; attributed 293.5 (38.6% of X); not worked with no failure 466.5 (61.4%).

The "no failure" row is made of the unworked MQLs in the control (259) and the unworked MQLs inside failure buckets that the control rate says would have been unworked anyway (501 unworked in buckets 1 to 9 − 293.5 = 207.5).

Inside bucket 1 (whole window, excess): imports owned by the queue 22 (12.1), no account with a real owner 30 (16.5), account holders 25 (13.7). Inside bucket 2: queue and no account 46 (26.7), queue and an account without an AD 34 (20.3), no account but routed by country to a real AD 41 (22.5).

Sensitivity: the post-drop P1 control has 5 MQLs and none unworked. Using the pre-drop P1 control rate there moves the whole-window excess from 293.5 to 289.7.

#### The residual: what drives the unworked MQLs in no failure bucket

Control set = bucket 10 (606 MQLs, 259 unworked; exploratory split by the plan's drivers):

| Driver | Value | MQLs | Unworked rate |
|---|---|---|---|
| Form group (I2) | Hand-raiser | 132 | 33.3% |
| | Webinar | 193 | 43.5% |
| | Gated | 169 | 42.6% |
| | Newsletter (before the cutoff only) | 112 | 52.7% |
| Product (I3) | Sentinel | 406 | 42.1% |
| | Beacon | 7 (low-n) | 57.1% |
| | n/a (webinar) | 193 | 43.5% |
| Priority (I16) | P1 | 91 | 33.0% |
| | P2 | 515 | 44.5% |
| AD load, MQLs the owner got in the prior 7 days (I14) | 0 to 2 | 190 | 42.6% |
| | 3 to 5 | 190 | 38.9% |
| | 6 or more | 226 | 46.0% |

The 259 unworked: webinar 84, gated 72, newsletter 59, hand-raiser 44. Hand-raisers and P1 are worked more, newsletter less (before the cutoff); load and product show no gradient (Beacon is 7 MQLs). A third or more of every group is unworked with no failure we can see.

### Table B: the drop from 2026-08-17

Worked rate: pre-drop 35.89% (314 of 875), post-drop 14.22% (33 of 232), a drop of 21.66 pts. Lift = how many points the period's worked rate would rise if that bucket's MQLs had worked at the control rate. The plan's counterfactual is the post-drop lift; a bucket that was equally common before the drop explains none of the drop, so the explained drop is post-drop lift minus pre-drop lift.

| Bucket | Share of MQLs pre → post | Worked rate pre → post | Post-drop lift (pts) | Pre-drop lift (pts) | Explains of the drop (pts) |
|---|---|---|---|---|---|
| 1 List import | 8.8% → 0% | 0.0% → n/a | 0 | 4.83 | −4.83 (hides part of the drop) |
| 2 No real owner | 10.3% → 13.4% | 0.0% → 0.0% | 8.64 | 5.66 | 2.98 |
| 3 Owner left | 0% → 12.1% | n/a → 0.0% | 8.00 | 0 | 8.00 |
| 4 Wrong AD or region | 0 → 0 (28 flagged, in 3) | n/a | 0 | 0 | 0 |
| 5 Alert not delivered | 0% → 26.3% | n/a → 0.0% | 17.01 | 0 | 17.01 |
| 6 Alert late | 0 → 0 | n/a | 0 | 0 | 0 |
| 7 Customer account | 6.5% → 6.0% | 0.0% → 0.0% | 3.92 | 3.59 | 0.33 |
| 8 Newsletter after 2026-06-30 | 4.5% → 16.4% | 0.0% → 0.0% | 10.19 | 2.45 | 7.74 |
| 9 Work logged, status not updated | 6.4% → 4.3% | 0.0% → 0.0% | 2.84 | 3.61 | −0.76 |
| **All failure buckets** | 36.5% → 78.4% | | 50.60 | 20.13 | **30.47** |
| Drop not explained by any bucket | | | | | **−8.81** |

- The 21.66-pt drop is fully accounted for: the buckets explain 30.47 pts. The control (no-failure MQLs) worked more after the drop (56.5% of 556 pre-drop, 66.0% of 50 post-drop, low-n), which gives the −8.81 unexplained.
- What changed is the mix: MQLs in a failure bucket went from 36.5% (319 of 875) to 78.4% (182 of 232) of all MQLs. Share of the 30.47 pts by bucket: alert not delivered 56%, owner left 26%, newsletter 25%, no real owner 10%, customers 1%, work logged −2%, imports −16%. The shares add to 100% and exclude the −8.81.
- Timing: the undelivered alerts begin on 2026-08-18 and the departed owners on 2026-09-01; the newsletter cutoff begins five weeks before the step; imports (one day in May) sit in the pre-drop period only.

Outside X (I18): 80 submissions never became MQLs: 48 hand-raisers on the v2 demo (28) and contact (20) forms, 20 newsletter and 12 buyers-guide fills (no rule explains them). Had the 28 demo submissions become MQLs they would be P1.

### Caveats

- The bucket order changes the split. Independent flag counts (all MQLs flagged, all unworked): imports 77, no real owner 173 (52 are also imports), owner left 28, wrong AD or region 28 (the same MQLs), alert undelivered 61, alert late 0, Customer 71, newsletter after the cutoff 114, work logged on an unworked MQL 67. Overlaps: newsletter after the cutoff also in no real owner 18, owner left or wrong AD 4, undelivered 7, Customer 8, work logged 1; imports and no real owner 52. By number of failure flags (1 to 8): 0 flags 672 MQLs (325 unworked); 1 flag 322; 2 flags 109; 3 flags 4. The newsletter bucket loses 37 of its 114 MQLs to earlier buckets (77 stay); a different order would move MQLs between these buckets (not recomputed).
- Imports and the missing alert (I1, I10) cannot be separated: every import lacks an alert.
- The attribution compares with a control; it is not an experiment. The excess is associated with a failure; the comparison does not prove cause. The control is itself unworked at 35% (P1) and 45% (P2) pre-drop, so failures account for 38.6% of X and the rest is the ordinary level.
- Bucket 9 is selected on the outcome (an unworked MQL with activity), so some of its excess is built in: any group picked for being unworked beats a control that includes worked MQLs. It also removes the 247 worked MQLs with activity from the control, which lowers the control unworked rate and adds to every other bucket's excess (buckets 1 to 8: 255.3 with it, 223.5 without). Alternative, flagging activity on any MQL (247 of the 314 with activity were worked): with the control keeping those MQLs, buckets 1 to 8 get 223.5 and bucket 9 gets no effect (raw −84.9); with the control excluding them, buckets 1 to 8 get 123.5 and bucket 9 raw −157.7. Under the alternative, activity does not predict an unworked MQL. The attribution above follows the plan and your decision to count it as a failure.
- Cells with n under 20 are low-n: post-drop P1 control (5 MQLs), Beacon residual (7), post-drop hand-raiser residual (5), post-drop bucket 9 (10).
- `ad_activity` has 379 rows; absence of activity is weak evidence, and the data has no reason codes for why a seller did not act, no routing-rule logic and no record of whether an alert was seen.
