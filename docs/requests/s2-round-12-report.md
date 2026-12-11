# S2 round 12 report

`IncidentDetail.scope` is filled in seeded mode. Contract unchanged (`schemas.py`, `openapi.json` and `api-types.ts` come from the director's commit).

## How it works

`read.incident_scope` runs S3's `build_feature_table` and `search_cuts` on the snapshot at `as_of`, with the incident's findings (those found by `as_of`) as the positive label, and returns the best pure cut, or null when none is found (fewer than 15 findings, or no cut at 95% purity). Nothing is written: no proposal, no check. In learning mode `scope` stays null; the proposal keeps its own scope. Time travel is a filter, so an incident seen early has a smaller cut or none.

When one cause sits in several values of one column, the search finds each as its own pure cut. They are joined into one condition listing the values, with support and total summed.

## The three known incidents (replay to 2026-10-08)

| Incident | Scope | Support of total |
|---|---|---|
| 1a, two v2 forms | `form_id = frm_contact_v2, frm_demo_v2` | 48 of 48 |
| 2b, three departed ADs | `account_has_territory_change = true` | 28 of 28 |
| 3a, #mql-emea | `notification_channel = #mql-emea` | 61 of 61 |

Tests in `tests/test_round12.py`: one per incident, plus as-of filtering (null at 2026-08-20, a smaller cut at 2026-09-05), nothing written, learning mode null.

## Limits

- 2b: the cut names the cause (the account's territory changed and routing still sent it to the old AD). It cannot name the three ADs: each has fewer than 15 inputs, below the search's minimum support. The ADs are in the incident's title and entity. `owner_inactive_at_assignment = true` and `owner_is_old_ad = true` are equally pure and tie on rank; the search picks the first.
- The three generic incidents get a scope too (for example `assigned_to = SYS-QUEUE`, 71 of 71).
- The joined value for 1a (`frm_contact_v2, frm_demo_v2`) is one condition with a comma list, so `cut_item_ids` does not match it as written.

## Verified

`pytest` 223 passed, `ruff` clean. A detail request takes about 0.1 s. Nothing was opened in a browser and nothing ran against Neon.
