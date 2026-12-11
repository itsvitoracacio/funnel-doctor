# S4 round 12 report

| # | Item | Status | PR |
|---|---|---|---|
| 1 | Incident panel Scope section from `incident.scope` | Done, waiting on S2's data. In seeded mode (no proposal) the section shows the condition text and "{support} of the {total} inputs that match went unworked", with no "proposed" label and no approve or reject buttons. Until S2's PR merges `scope` is null, so it shows a dash (seen in the capture against the current API). With a proposal (learning mode) the section is unchanged. | this PR |
| 2 | Weekly: dimming only from the Reported and Corrected labels | Done. Chart lines and the limits label no longer set the hover state; chart tooltips are unchanged. | #72 |
| 3 | Monitor legend above the chart, no cut-off sentence | Done. The legend sits above the chart, with "last 60 days" on its right. | #70 |
| 4 | Time-travel bar without slider, play and speed | Done. The as-of and frontier groups, the "now" button and the advance confirmation stay. | #71 |

`bun run gen:api` produced no diff: `IncidentDetail.scope` was already in `dev`.

## Not verified

- Item 1 with real data: the seeded API here predates S2's change, so the condition text and support sentence were not seen rendered. They reuse `condText` from the proposal scope.
- Item 2 hover: not exercised with a real pointer; the change is removal of the chart's hover handlers.
- Captures (one per item) are in `~/Downloads/s4-r8/r12-*.png`, not committed. The panel capture uses a copy of the open panel's DOM in a plain box.
