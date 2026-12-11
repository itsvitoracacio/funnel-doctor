# S2 round 9 report

All five items done, plus round 9b (below). Full suite: 207 passed, ruff clean. New tests: `api/tests/test_round9.py` (14), `test_round9_breach.py` (2). Not checked: browser, Neon, live model. Apply migrations `004_sim_end.sql` and `005_incident_groups.sql` before the deploy (`scripts/db.sh migrate`).

## 1. Incidents by root cause: done

`engine/grouping.py` maps each finding to a group key. `entity_key` lists the members, `group_key` (new column) identifies the group, and the title names it.

| Cause | Group key | Incident at 2026-10-08 |
|---|---|---|
| 1a | the changelog change before the outage (2026-08-04, forms rebuilt) | "2 v2 forms never become MQLs", 48 findings |
| 2b | the territory change (effective 2026-09-01) | "MQLs routed to 3 ADs who left the territory", 28 findings |
| 3a | channel | "Alerts to #mql-emea fail with channel_not_found", 61 findings |
| generic | step and form | unchanged |

A member that joins later updates `entity_key` and the title. Auto-resolve of a group waits until every member has recovered.

## 2. Trickle findings: done

- Findings of an open group attach at any rate. The 15-findings rule applies only to opening, over `GENERIC_WINDOW` = 28 days.
- A finding after a person resolved the incident opens a `prevention_breach` incident in the same id sequence: `check_id` null, title "Prevention breach: ...", `breach_of` in the `detected` event. Later findings join that breach incident.
- A generic incident auto-resolves only after 28 quiet days (was 7), so one that still gets trickle findings stays open. Specific causes need 7 quiet days and recovery, as before; none of the three known causes recovers in this data.
- A quiet auto-resolve reopens nothing: new findings need the 15-findings rule again.

Backtest over the full history (2026-04-01 to 2026-10-08):

| Window | Incidents | Notes |
|---|---|---|
| Round 8 (7 days, per entity) | 8 | 2 generic, 2 + 3 + 1 specific |
| 7 days, grouped | 5 | 2 generic, 3 known causes |
| 14 days, grouped | 8 | 5 generic, 3 known causes |
| **28 days, grouped (picked)** | **10** | 7 generic, 3 known causes |

28 days stays under the 15-incident limit. The three known causes keep their incident at every window, with 48, 28 and 61 findings. The 28-day window opens four generic "Sales activity keeps failing" incidents (webinar, buyers guide, newsletter, sanctions report forms) that the 7-day rule never reached.

## 3. Free-mail never-MQLs: done

A form submission with no MQL from a free-mail domain, after the last free-mail MQL in the data up to `as_of` (2026-07-09 15:33 UTC today), gets `mql_created` skipped with "free-mail submissions stopped creating MQLs after 2026-07-09; treated as intentional". It is healthy, `outcome` `excluded`, opens no incident, and no longer counts toward outage detection or 1a (still 48).

At 2026-10-08: 808 unworked, 32 excluded (at 2026-09-30: 786 unworked, 32 excluded, 26 within window). Excluded rows read as `healthy` in the activity chart. The weekly series counts MQLs only, so it never included them. S3's `cuts.py` calls `health_outcome`, so it sees `excluded` with no change.

## 4. Replay end: done

`SIM_END` is 2026-10-09T00:00:00Z in `constants.py`, in migration 001's default and in migration 004 for existing databases. `events/activity`, `read.frontier`, `oracle_eval.py` and the tests follow it (191 ticks, last at 2026-10-08 23:59:59 UTC). Not touched: `scripts/deploy-day.sh` and `docs/deploy-day.md` (S5's).

One change outside S2's files: `data/weekly.py` stops the week list at the week of the last MQL, so the days after the data ends add no empty 28th week.

Counts at 2026-10-08 against 2026-09-30:

| | 2026-09-30 | 2026-10-08 |
|---|---|---|
| unworked | 786 | 808 |
| worked | 343 | 347 |
| within window | 26 | 0 |
| excluded | 32 | 32 |
| week of 09-21 | window open | final (30 created, 5 worked, matches the team report) |
| week of 09-28 | window open, 21 created, 1 worked, not yet reported | final, 21 created, 5 worked, reported 21 and 5 |

The weekly chart's last week turns final. Corrected series for that week: 22 created, 7 worked.

## 5. Tests: done

Grouping and titles, group keys, one incident per known cause, id sequence and total, attach after a quiet stretch, 15-rule only for opening, quiet auto-resolve vs trickle, prevention breach, free-mail counts and reason, replay end, last weekly week final. Existing tests updated for one incident per cause, 800 failed and 48 `mql_created` failures at 09-30, 191 ticks and 28 weeks.

## Round 9b: generic incidents on system steps only: done

Generic incidents open only for `capture`, `mql_created`, `routed` and `notified` (`SYSTEM_STEPS` in `engine/rules.py`). A failure at `sales_activity` or `status_updated` never opens or joins a generic incident; those rows stay `unworked` in Monitor and in the counts. The 28-day opening window, attach at any rate, `prevention_breach` and the three known-cause incidents are unchanged. SPEC section 3 updated.

Seeded mode, full replay to 2026-10-08:

| | Before 9b (28 days) | After 9b |
|---|---|---|
| Incidents | 10 | 6 |
| INC-001 | Sales activity: webinar form (04-23) | queue, 2026-05-19 |
| INC-002 | Sales activity: buyers guide (04-28) | list import, 2026-05-19 |
| INC-003 | Sales activity: newsletter (04-30) | queue, 2026-07-16 |
| INC-004 | Sales activity: sanctions report (05-18) | 1a, 2 v2 forms |
| INC-005 | queue, 2026-05-19 | 3a |
| INC-006 | list import, 2026-05-19 | 2b |
| INC-007 | queue, 2026-07-16 | none |
| INC-008 to INC-010 | 1a, 3a, 2b | none |
| Known causes | 1a, 3a, 2b: 48, 61, 28 findings | unchanged |

Unworked and excluded counts at 2026-10-08 are unchanged (808 and 32).
