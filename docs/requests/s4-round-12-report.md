# S4 round 12 report

| # | Item | Status | PR |
|---|---|---|---|
| 1 | Incident panel Scope section from `incident.scope` | Done. With S2's field on `dev`, the Proposal tab shows the condition text and "{support} of the {total} inputs that match went unworked", with no "proposed" label and no approve or reject buttons. A dash when `scope` is null. With a proposal (learning mode) the section is unchanged. Seen against the new API: INC-3a shows "Alert channel is #mql-emea, 61 of the 61 inputs that match went unworked"; INC-2b has a null scope and shows a dash. | #75 |
| 2 | Weekly: dimming only from the Reported and Corrected labels | Done. Chart lines and the limits label no longer set the hover state; chart tooltips are unchanged. | #72 |
| 3 | Monitor legend above the chart, no cut-off sentence | Done. The legend sits above the chart, with "last 60 days" on its right. | #70 |
| 4 | Time-travel bar without slider, play and speed | Done. The as-of and frontier groups, the "now" button and the advance confirmation stay. | #71 |

`bun run gen:api` produced no diff: `IncidentDetail.scope` was already in `dev`. Captures were taken after rebasing on `dev` with S2's PR (#74) and restarting my local API.

## Not verified

- Item 1 on the generic incidents (two-condition scopes such as form id none plus free email): not opened in the panel; the condition text reuses `condText` from the proposal scope.
- Item 2 hover: not exercised with a real pointer; the change is removal of the chart's hover handlers.
- Captures (one per item) are in `~/Downloads/s4-r8/r12-*.png`, not committed. The panel capture uses a copy of the open panel's DOM in a plain box.
