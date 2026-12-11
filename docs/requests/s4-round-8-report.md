# S4 round 8 report

Each item has one Interceptor capture, saved in `~/Downloads/s4-r8/` on the machine that ran it (not committed). Captures were taken against a local API in learning mode (`DETECTION_MODE=learning`, simulation advanced to 2026-08-20, dry-run delivery) so proposals exist, and against the seeded API at 2026-09-30 for the lists and charts. The DOM-render screenshot cannot draw the Radix side panel, so for items 9 to 14 I copied the open panel's real DOM into a static box and captured that.

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Collapse button on the name row; collapsed shows only the logo icon | done | `01a-sidebar-expanded.png`, `01b-sidebar-collapsed.png` |
| 2 | Main bottom padding is normal page padding | done | `02-bottom-padding-system.png`; computed padding-bottom 20px, same as top |
| 3 | Whole page scrolls; table headers sticky on every table | done | `03-sticky.png` is the top of the page only (the renderer ignores scroll). After scrolling 5000 px the header cells measured top 48 px, right under the 48 px top bar |
| 4 | Whole header cell takes the hover color | partial | The cell carries `hover:bg-hover` (class and CSS rule checked). A synthetic hover does not set `:hover`, so no pixel capture of the hovered state |
| 5 | Clipped column; no focus outline; label above chart; legend apart | done, outline unverified | `05-chart-clip.png`: column drawn at the cap with a slash, true total (16) printed above it. The "last 60 days" label sits above, right-aligned; the legend is below with space. The outline rule (`.recharts-wrapper *` has no outline) is in CSS; I did not click a bar to see it |
| 6 | Incidents table: Opened first, INC id and step first, name muted below, SLA under the next step | done | `06-incidents-table.png` |
| 7 | Empty filter keeps headers and shows "0 incidents" | done | `07-incidents-empty.png` |
| 8 | Weekly: plain tooltips, legend glyphs match, no verification section, dots not clickable, series hover | partial | `08-weekly.png` shows the legend glyphs, no verification table and no click handler on dots. The hover tooltip ("Week of …"), the series tooltips and the dimming on hover need a real pointer; a synthetic event did not trigger them, so they are not captured |
| 9 | Incident panel header, four rows | done | `09-incident-header.png` |
| 10 | Scope card in sentences | done | `10-scope-card.png` |
| 11 | Prevention card | done | `11-prevention-fix.png` |
| 12 | Fix card | done, one reading | The "obvious check" was not found in the data. I treat it as: a card with nothing to say is not shown, so Prevention and Fix render only when they have a description |
| 13 | Affected sample rows not clickable | done | `13-affected-sample.png`; the tab panel has no links except "see all in Monitor" |
| 14 | Timeline detail lines, alerts table, card padding | done | `14a-timeline.png`, `14b-alerts.png` |

## Notes for other sessions

- Meaning used for the numbers on the scope card, from `schemas.py`: support is the unworked inputs inside the cut and total is all inputs inside it, so "15 of 15 inputs that match went unworked". Purity is the share unworked. Chance matches are the pure cuts found when the unworked labels are shuffled; zero reads as "unlikely to be luck". The brief's example "15 of 137 unexplained inputs" does not match the schema (support over total gives purity), so I used the schema's meaning.
- The backtest line says "caught X of Y known bad rows", where Y is the cut's support. "Flags on average N days before the response window closed" is `earliest_catch_lead_hours`; the field is measured against the window closing, not against the sales team noticing.
- Runner-up reasons are computed in the UI from the same order S3 uses (purity, then support, then fewer conditions), plus one line for structural versus attribute ties. They would be more exact as a field on `Cut`.
- With the current S3 code, INC-001 picks `customer_status = none` over `has_account = false` for the same rows, which is S3's item 1.
- Check template names and "what it flags" lines come from a map in `web/lib/plain.ts`; the API has no endpoint that lists templates.
- Local setup used: migrations 002 and 003 applied to my local database; a second local database in learning mode on port 8011. Nothing ran against Neon or Vercel.
