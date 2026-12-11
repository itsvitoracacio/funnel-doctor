# S2 round 11b report

No contract change; `schemas.py` untouched. All values arrive in `steps_detail[].lookups[].result` rows. `owner_now`, names and `status_today` are display only: no check or detection rule reads them.

| # | Field | Where it arrives | Test |
|---|---|---|---|
| 1 | Contact `first_name`, `last_name` | New `contacts` lookup in the `mql_created` step (also for list imports and inputs with no MQL): `contact_id`, `first_name`, `last_name`, `email`, `account_id` | `test_contact_first_and_last_name_come_from_contacts`, `test_contact_names_are_present_for_list_imports_and_for_inputs_without_an_mql` |
| 2 | `current_owner` | `mql_events` lookup row (`mql_created`), and a new `accounts` lookup. The account's AD as of `as_of` | `test_current_owner_is_the_account_owner_as_of_the_snapshot`, `test_current_owner_does_not_see_a_change_after_as_of` |
| 2 | `owner_at_mql` | Same two places. The account's AD on the MQL date | `test_owner_at_mql_is_the_owner_on_the_mql_date` |
| 3 | `source` | `mql_events` lookup row, and the `capture` lookup. It is `form_submissions.source`; `null` for list imports. The raw `mql_events.source` moved to `mql_source` | `test_source_is_form_submissions_source`, `test_source_of_a_list_import_is_empty_not_the_mql_source` |
| 3 | `status_today` | `mql_events` lookup row. The table's value today, not the status as of `as_of` (the lookup note says so) | `test_status_today_is_mql_events_status_today` |
| 4 | `assigned_by` | `routing_log` lookup row, with `mql_id`. When there is no row, `result` is `[]` and the note reads "No routing_log row for this MQL, so assigned_by and assigned_to are not available." | `test_assigned_by_comes_from_routing_log`, `test_an_empty_routing_lookup_says_so` |

The `mql_events` lookup now returns the whole row: `mql_id`, `mql_timestamp`, `contact_id`, `trigger_form_id`, `trigger_submission_id`, `source`, `mql_source`, `owner_at_mql`, `current_owner`, `priority`, `status_today`.

## Owners are derived, not copied

`mql_events.current_owner` and `owner_at_mql` hold the same value on every row and `current_owner` differs from `accounts.ad_owner` on 201 of 1,107 rows, so neither column is the account owner. Both values are rebuilt from `accounts.ad_owner` with later territory changes undone, so a replay does not see a change that has not happened yet. A contact with no account has no owner (dash).

## For S4

The panel reads `first name` and `last name` as `null` today (`rowFields` in `event-detail.tsx`). They now come from the `contacts` lookup of the `mql_created` step: `first(find(step, "contacts"))`. The other fields need no UI change.

## Verified

`pytest` 217 passed, `ruff` clean. Nothing was opened in a browser and nothing ran against Neon.
