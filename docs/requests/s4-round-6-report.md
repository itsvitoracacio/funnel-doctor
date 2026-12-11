# S4 round 6 report

Branch `feat/s4-web-r5`, rebased on `dev` after the round 6 contract (types regenerated, no diff). Lint, `tsc` and `bun run build` pass. **No Interceptor captures were taken**; Vitor checks the UI himself. Nothing below is browser-verified. A local API on the rebased code returns `health` and `outcome`; `/api/proposals` returns `[]`.

## Tier 1

1. Name dialog on first load (stored in `localStorage` as `fd:actor`, editable from the sidebar footer, not dismissible until a name is saved). Acknowledge, resolve, approve, reject and confirm send it as `actor`. The incident panel shows who and when for acknowledge and resolve; a missing actor shows only the time.
2. Table columns `health` and `outcome` replace the verdict; the same two chips head the row panel. The chart keeps its colors and says "within window". The verdict filter stays (the API has no health or outcome filter), with "within window" as the label for `in_progress`.
3. Time bar: previous and next Monday, previous and next day, the date box and the slider. Moving past the frontier (including play) stops and shows a confirmation naming the date range and a "send alerts" checkbox, default off, with a line saying what that means. The old advance and deliver controls are gone.
4. Incident ids show as returned. Status chips cover `monitoring` and `archived`; `prevention_breach` incidents carry a red "prevention breach" label in the panel and the list. The list hides `archived` along with `resolved`.

## Tier 2 (written against the schema, never seen with data)

5. Row panel: a "checks" box after the trace lists `check_results` (status, reason, lookups, live-since date). It is absent when the list is empty.
6. Incident panel: a "proposal" box in the first tab for incidents with a `proposal_id`: scope cut (conditions, support, purity, chance matches), runner-up cuts, hypotheses with evidence, the proposed check, backtest, prevention and fix parts, monitoring progress. Buttons: Approve and Reject (asks for a reason) while `proposed` and scoped; "confirm prevention done" or "confirm fixed" for a part awaiting confirmation. An unscoped proposal shows an "Unscoped" label and no Approve. Action errors (the stub answers 501) show in the box.

## Not verified or assumed

- Everything visual, and every action against the real proposals routes (stubbed today).
- The monitoring bar and the "no resolved_by on auto-resolve" display depend on S2's data.
- I show the proposal in the first incident tab; move it if Vitor prefers its own tab.
