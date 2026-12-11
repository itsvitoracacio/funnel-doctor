# S4 round 11 report

| # | Item | Status | PR |
|---|---|---|---|
| 1 | Row panel: two columns, lookups styled apart | Done | #61 |
| 2 | Incident panel: same layout, no Entity line | Done. The panel PR is stacked on #61 (it adds the shared `KeyValues`), so merge #61 first. | #62 |
| 3 | Reported and Corrected definitions on hover only | Done. Legend label tooltip and a definition line under each series name in the chart tooltip. No definition text on the page (checked in the DOM). | #63 |
| 4 | System page expected values | Done. `API health: expected ok`, `Environment: expected prod or dev`, `Version: expected a commit id`. An environment other than prod or dev, and a version that is not a commit id (including "unknown"), show in the failing style (bold red). | this PR |

Captures, one per item, are in `~/Downloads/s4-r8/r11-*.png` (not committed). The two panel captures show the open panel's DOM copied into a plain box, because the screenshot renderer cannot draw the side panel.

## Fields the API does not return (for S2)

Row panel rows that show a dash today:

- Contact `first_name` and `last_name` (the trace says they are read, but no value comes back).
- `current_owner` and `owner_at_mql` (accounts.ad_owner at two points in time); the `mql_events` lookup result does not carry them.
- `source` (form_submissions.source) and `status_today` (mql_events.status_today).
- `assigned_by` (routing_log), when the routing lookup is empty.

These would go in `EventDetail` (top level), or in the lookup result rows. The panel already reads them from the lookups when present, so no UI change is needed once they arrive.

## Not verified

- The Version row's passing state (a real commit id) was not seen: my local API reports "unknown". Local environment also reads `local`, so it shows the failing style, which is the intended behavior for a value other than prod or dev.
- Hover tooltips (item 3) were not triggered in a browser.
