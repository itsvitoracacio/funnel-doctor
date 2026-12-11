# S4 round 5 report

Branch `feat/s4-web-r5`. Built, linted (`bun run lint` clean) and built (`bun run build` passes). **No browser or pixel verification was done for any round 5 UI**: Interceptor pixel captures hung, the DOM-render capture stopped at its preflight (the test context needs the friendly name `interceptor-test` set in the extension popup, a step only Vitor can do), and Vitor then took over checking the UI himself. The brief's capture list (Monitor with panel, day filter, Incidents panel, time bar open and closed, sidebar collapsed, 390 px) is therefore **not done**.

## Built

- App shell: collapsible sidebar (Monitor, Incidents, Weekly, System), top bar with breadcrumbs, page search (`/` or Cmd+K) and per-page buttons.
- Monitor: daily stacked chart from `/api/events/activity` (click a column to filter by `day`), table below, right-side panel on `?event=ID`.
- Incidents: same density, right-side panel on `?incident=ID`. The incident full page no longer exists; `/incidents/ID` redirects to the panel.
- Time travel hidden behind a floating button (bottom right) that opens a bottom bar; an "as of" chip in the top bar when `as_of` is not the frontier.
- Weekly and System inside the shell.

## Not verified

- The DeLorean button is a **placeholder SVG** that nobody has looked at or approved.
- Chart column click (via recharts `activeLabel`), sidebar state restored from its cookie, the 390 px layout and the time bar were never exercised in a browser.
- The Escape key may also fire the page handler while a panel is open.
- `bun run dev` showed a blank page on a hard load once; production builds are fine. Undiagnosed.

## Changes Vitor asked for directly (no director)

- Monitor table: fewer columns (time, input, contact id, priority, verdict, failed step, cause), all-caps headers, cell padding, colored verdicts. The input column shows `item_id` until the API exposes `mql_events.source`.
- Sidebar slightly darker than the page on every page.
- Panels at 50% of the screen, scrollbar space reserved, closing slides out to the right.
- Monitor panel rebuilt after nine review rounds: header with id, priority, verdict and incident label; received and window-end dates; contact and account box (click to copy); progress dots (click a dot to open its step); a tracing-style box listing only steps that happened, with sub-steps showing the lookups, matched keys and created values; failed steps flagged.
- Incident panel rebuilt to match: name as the heading with severity and status on the same row; two meta lines (id, items, at stake; opened, acknowledge by, resolve by); tabs for cause and diagnosis, affected sample, timeline and alerts. Delivery status shows `dry run` instead of the earlier wrong "in progress".
- Acknowledge and resolve buttons keep their old place until the next director round.

## Requests to the API session

- `s4-event-source.md`: expose `mql_events.source`.
- `s4-trace-and-contact-name.md`: contact name, a `trace` array per step, a checks registry with `active_from`, full lookup rows.
- `s4-events-incident-filter.md`: `incident_id` on `GET /api/events`. Until then "see all in monitor" filters by cause.

## Incident to know about

Port 8000 was held by another session's API (`funnel_doctor_dev`). My `POST /api/sim/reset` and `/advance` reached it and re-ran its simulation as a dry backfill to 2026-09-30. Any rehearsal or live-demo state on that process was lost. I did not kill it; my stack now runs on API 8010 and web 3010.
