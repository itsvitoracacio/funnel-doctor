# S4 round 13 report

| # | Item | Status |
|---|---|---|
| 1 | Time-travel button image | Done: `time-travel.png`, same 48 px button, 40 px image. The DeLorean component is deleted. |
| 2 | Sidebar logo and favicon | Done: the cropped `funnel-doctor-icon.png` (42 x 52, less whitespace) at 20 px tall (the old icon was 16 px; raised because the subject read too small), also in the collapsed sidebar; `web/app/icon.png` added, `favicon.ico` removed. |
| 3 | Time bar as wide as its content | Done. The bar no longer stretches; the confirm dialogs sit under the controls and do not set its width. |
| 4 | Frontier back buttons | Done in the UI: previous Monday and previous day open the dialog "This erases everything after <date>. Alerts will be sent again when you advance.", call `POST /api/sim/rewind`, and move `as_of` to the new frontier if it was later. Titles updated. |
| 5 | Incidents tabs | Done: Incidents (as before), Watchlist (segment text, start date, counts, share before, rating, status badge, dismissal reason and disproving input, promoted incident link, status filter), Opportunities (weekly counts and samples). Empty Watchlist shows the learning-mode text. |
| 6 | System, How it works | Done: the System page has two tabs; `How it works` renders `docs/how-it-works.md` (seeded figure, method figure, model calls, thresholds, big table). Figures are served from `web/public/how-it-works/`. |
| 7 | Mock data | The Opportunities tab reads the real `GET /api/opportunities` (`weeks[].week_start`, `count`, `sample_items`, `total`; the UI shows the newest week first). The Watchlist tab still uses sample data when `GET /api/watchlist` answers 404, with a note on the page, and reads the real endpoint as soon as it exists. |

## Verified

`bunx tsc --noEmit`, `bun run lint` and `bun run build` pass; `bun run gen:api` produces no diff on top of `dev`. Interceptor captures in `~/Downloads/s4-r8/` (not committed):

- `r13-timebar`, `r13-rewind-dialog`, `r13-timebar-after`: the narrow bar, and the rewind dialog.
- `r13-incidents`, `r13-watchlist`, `r13-opportunities`: the three tabs. Opportunities is real data (64 inputs, newest week first); Watchlist is sample data.
- `r13-how`, `r13-how-2`, `r13-how-3`: the full How it works tab, with the seeded figure, the method figure, the model calls, thresholds and big table sections.
- `r13-logo`, `r13-logo-collapsed`: the sidebar logo at 20 px, expanded and collapsed.
- **Rewind, end to end:** the API was S1's `feat/s1-round-13` (PR #82) with `dev` merged in, on a migrated local database, in dry-run delivery mode. With `as_of` 2026-09-30 and the frontier at 2026-09-30, I clicked frontier "‹ day" and confirmed the dialog. The UI sent `POST /api/sim/rewind` (200), the frontier went to 2026-09-29, `as_of` moved to 2026-09-29 and the dialog closed.
- The favicon link serves `/icon.png` (200, image/png); `/favicon.ico` is 404.

## Not verified

- **Watchlist:** only sample data seen; the real endpoint is not on `dev`.
- **`detection_mode`:** the UI reads it from `SimState` for the empty Watchlist text, but S1's branch does not return it yet, so I did not see the learning-mode text. The type is not generated; it is read through a local cast until S1's PR merges and `gen:api` adds it.
- **Rewind:** the "previous Monday" button and rewinds past incident resolutions were not exercised, and I did not re-run the check after S1's "new breach and monitoring rules".
- **Favicon:** I checked the link and the file, not the browser tab.
