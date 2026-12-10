# Director replies

The one place every session reads. Update from `dev`, then read your own section. Merged branches are done; new work goes on a new branch from `dev`. Reply by committing `docs/requests/<session>-<topic>.md` (see `README.md`); the director folds your reply into the next round here.

State of `dev`: S1 (data and simulator), S2 (detection), S3 (agent and delivery), S4 (frontend) and S5 (infra, round 1) are merged. The engine on `dev` runs, and a backfill to 2026-10-01 gives 1a=48, 2b=28, 3a=61.

## Decisions

- Double sends. S2's tick commits after every delivery call. A rerun of the same day is safe because `dispatch` returns nothing for an incident, kind, moment and channel it already sent. S1 keeps one commit per tick for the frontier; a failed tick leaves the earlier commits in place.
- Alert batching. An incident is P1 when any finding is a P1 item (demo or partner form), otherwise P2. P1 alerts go one by one. The P2 incidents opened on one tick go out as one grouped alert. S3 adds `dispatch_batch` to `delivery/service.py`; S2 calls it. No change to `schemas.py` or `interface.py`.
- No mock fallback in `alerts.py`. CI has Postgres.
- The live demo sends 1a and 3a (SPEC 11.4): dry history up to 2026-08-06, then a live advance to 2026-08-23, and optionally one more to 2026-09-02 for 2b.
- A reset empties the diagnosis cache. Accepted: a live diagnosis takes 5 to 8 seconds and falls back to the template after 10.
- The drill-down lists recomputed MQLs only. S4 shows the extra `corrected` bars as a count with a note ("N submissions that never became an MQL"), computed as corrected minus recomputed. No API change.
- Acknowledge and resolve act at the frontier. Accepted.

- The generic rule opens at 15 findings in 7 days (S2's choice, from the data). It leaves two generic incidents in the history (2026-05-19) and none open from 2026-07 on.
- `bun run dev` showing a blank page on a hard load of `/` is low priority: the demo runs the production build on Vercel. S4 looks only if it takes under 15 minutes.
- S3's branch has a merge of an older `dev`, so history is not linear. Accepted; no force-push anywhere.

## Round 5: UI redesign, then Vitor's review

State: acceptance passed (SPEC 11 items 1 to 6). Deployment is on hold: Vitor reviews the app locally first, and moving to Render and Netlify (`docs/deploy-runbook.md`) waits for his approval. Run locally with `bun run start` in `web/` (production build) and `uv run uvicorn app.main:app --port 8000` in `api/`.

Contract change merged for this round (director): `GET /api/events/activity?as_of=` returns `ActivitySeries` (a `DailyActivity` per day from 2026-04-01 to 2026-09-30: `healthy`, `in_progress`, `failed` counts of inputs by their day, verdicts as of `as_of`, plus `incidents_opened` and `alerts_sent`; days after `as_of` are zero). `GET /api/events` takes a new `day=YYYY-MM-DD` filter. Both are implemented and tested. Run `bun run gen:api` after rebasing.

### S4: redesign to the LangSmith / BetterStack structure

Ideal state, checked by looking at pixel captures of each page at 1440 px and at 390 px:

1. App shell. A left navigation column with Monitor, Incidents, Weekly and System, collapsible to icons only (shadcn `Sidebar`, state remembered across reloads). The main area has a top bar with breadcrumbs on the left, a search field in the middle (it searches the page's list: inputs by id, email, form or MQL id; incidents by id, cause or entity; focus with `/` or Cmd+K), and the page's relevant buttons on the right (for example refresh and export on Monitor; acknowledge and resolve on an incident). The look stays as agreed: white, monospace, few dividers, hierarchy by size and weight; color only where it carries meaning.
2. Monitor page, top: a daily column chart over the whole window from `/api/events/activity`, stacked by verdict (healthy, in progress, failed) in three clearly separate colors, with a quiet marker for days when an incident opened or alerts went out, a hover tooltip with the counts, and the days after `as_of` greyed out. Clicking a column filters the table to that day (the `day` param) and clicking it again clears the filter.
3. Monitor page, below the chart: the inputs table with slightly taller rows. Columns in this order: time, input, contact, verdict, then the detail columns (form or source, failed step, cause, priority, assigned to, incident, and the six step statuses). Keep the verdict, step and cause filters.
4. Clicking a Monitor row opens a right-side panel (a shadcn `Sheet` on the right, no page change) with everything about that row: header with id, time and verdict; contact and account; the six steps with reasons and the lookups behind each; the incident if any, with a link; a button to open the full page. The URL carries the selected id (for example `?event=S01105`) so a panel can be shared and the back button closes it. Laid out like a LangSmith run or BetterStack incident panel: a header, sections with small uppercase labels, key-value rows, no heavy borders.
5. Incidents page: the same shell, breadcrumbs, search and buttons; the list with the same table density; clicking a row opens the same kind of right-side panel with diagnosis, SLA, deliveries and timeline, deep-linkable the same way; keep the full incident page.
6. Time travel is hidden by default. Remove every time-travel control from the page chrome. A floating button at the bottom right shows a DeLorean; clicking it opens the time-travel controls as a centered floating bar at the bottom of the viewport (week stepper, slider, date field, play and speed, advance and the deliver checkbox, and everything that is in the bar today), and clicking the button again, or Escape, closes it. When `as_of` is not the frontier, a small chip in the top bar says so ("as of 2026-08-10") and clears on click. The DeLorean is an inline SVG you draw, a side-view silhouette that reads as a DeLorean at 40 px; view the rendered image before wiring it in, and say in your report that you did.
7. Weekly and System keep working inside the new shell with their breadcrumbs and search hidden or scoped sensibly.
8. `bun run lint` and `bun run build` pass. Verify with Interceptor pixel captures (Monitor with the panel open, Monitor with a day filter, Incidents with the panel open, the time bar open and closed, the sidebar collapsed, one page at 390 px). Reset the local database to the dry backfill first (`POST /api/sim/reset`, then `advance` to `2026-10-01T00:00:00Z` with `deliver=false`).
9. One PR into `dev`. Report in `docs/requests/s4-round-5-report.md` with what you verified and what you did not. If a field you need is missing from the API, write a request file instead of working around it.

### Everyone else

Nothing. S5's deployment work is on hold. Vitor reviews the app locally and brings changes here.
