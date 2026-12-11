# S4 round 7 report

Three small PRs, stacked: #40 (items 1 to 8), #41 (items 11 to 16), and the Weekly and System PR (items 9 and 10, plus this report). `bun run lint`, `tsc --noEmit` and `bun run build` pass on each. **No Interceptor captures were taken for any item; Vitor reviews the UI himself.** "Done" below means built to the brief and compiled, not seen in a browser.

| # | Status | Note |
|---|---|---|
| 1 | done | One map, `STEP_LABEL` / `stepLabel` in `web/lib/api.ts`, used by the table, filters, panels and trace. Alert and reason text come from the API; S2 owns those nouns. |
| 2 | done | Token `--hover` (`oklch(0.945 0 0)`, lighter than the old 7% black) used by table rows, panel rows, selected rows and the outline and ghost buttons. |
| 3 | done, unverified | Collapse button above Monitor; nav icons stay in place (the header keeps its height); the name is `nowrap` and clipped. The shell renders a still sidebar-shaped placeholder until hydration; an inline script in `<head>` reads the `sidebar_state` cookie so the placeholder has the stored width. Skeleton pulse removed. |
| 4 | done | Refresh and Export removed from Monitor and Incidents. |
| 5 | done | Priority, Health, Outcome and Failed step open checkbox lists. The three dropdowns are gone. The API has no such filters, so the page loads every input (all pages of 200) and filters in the browser. |
| 6 | done, "+ column" skipped | Incident column from `incident_ids`. Chips are never bold. |
| 7 | done, unverified | Last 60 days ending at the as-of day; bars muted, legend swatches bright, hovering a legend item dims the others; the y-axis is capped at 1.25 times the 90th percentile of daily totals; a clipped column gets a white slash and its true total above it. |
| 8 | done | Chart and table header fixed, only rows scroll, the table fills the page height. |
| 9 | done, unverified | XmR for all three charts, per series (reported, corrected), limits from closed weeks only. Out-of-limits dots are red; runs of 8 get a ring. Series colors are tokens `--series-reported` and `--series-corrected`. Definitions are tooltips on the legend names; the section is gone. Clicking a dot still opens the MQL drill-down (not on the percentage chart). |
| 10 | done | Each panel has a title, a sentence and an "expected:" line; failing values say so in words. The heartbeats panel counts failures in the last 24 h. |
| 11 | done | Monitor padding and hover; header filters for Severity, Status, SLA status, Proposal state; the SLA column shows the next due step in days, hours and minutes. Monitoring incidents show by default; resolved and archived hide behind the toggle or a status filter. Proposal state comes from `GET /api/proposals`. |
| 12 | done | Id and state left; Acknowledge and Resolve right, square, mono; the next action is black, the other outlined and disabled. |
| 13 | done | Label, date, third line (person, or "3 h left", "2 h over", "ok", "late 2 h"). "Opened" shows "system" as its person (an assumption). Acknowledged and resolved stay visible with who and when. |
| 14 | done | Tabs Proposal, Affected sample ("10 of N" next to its title), Timeline, Alerts. |
| 15 | done | Cause and Diagnosis boxes replaced by Scope, Diagnosis, Prevention, Fix. Diagnosis holds the incident's reason, root cause and solution plus the hypotheses with evidence; confidence sits next to the Diagnosis title (the proposal has no confidence field, so it is the incident diagnosis' value). |
| 16 | done, unverified | Approve and Reject per part (`part` sent, reject asks for a reason). Mark fixed (`confirm` with part `fix`) when the fix awaits confirmation. After fix approval the Fix section lists the affected rows with a link to Monitor filtered by `?incident=`. Per-row marking not built. |

## Notes

- Never run against real proposals: the proposal routes were stubs when I wrote this; the Proposal tab is built against the schema.
- The DeLorean button is still an unseen placeholder.
- The old `s4-events-incident-filter.md` request is superseded for the link (filtering happens in the browser); the API filter would still be cheaper than loading every input.
