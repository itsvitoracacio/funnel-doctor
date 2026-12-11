# S4 round 13 report

| # | Item | Status |
|---|---|---|
| 1 | Time-travel button image | Done: `time-travel.png`, same 48 px button, 40 px image. The DeLorean component is deleted. |
| 2 | Sidebar logo and favicon | Done: the cropped `funnel-doctor-icon.png` (42 x 52, less whitespace) at the old icon's height (16 px), also in the collapsed sidebar; `web/app/icon.png` added, `favicon.ico` removed. |
| 3 | Time bar as wide as its content | Done. The bar no longer stretches; the confirm dialogs sit under the controls and do not set its width. |
| 4 | Frontier back buttons | Done in the UI: previous Monday and previous day open the dialog "This erases everything after <date>. Alerts will be sent again when you advance.", call `POST /api/sim/rewind`, and move `as_of` to the new frontier if it was later. Titles updated. |
| 5 | Incidents tabs | Done: Incidents (as before), Watchlist (segment text, start date, counts, share before, rating, status badge, dismissal reason and disproving input, promoted incident link, status filter), Opportunities (weekly counts and samples). Empty Watchlist shows the learning-mode text. |
| 6 | System, How it works | Done: the System page has two tabs; `How it works` renders `docs/how-it-works.md` (seeded figure, method figure, model calls, thresholds, big table). Figures are served from `web/public/how-it-works/`. |
| 7 | Mock data | `web/lib/watch.ts` calls the real endpoints and uses sample data only on a 404; a note on the page says so. Neither endpoint is on `dev` yet. |

Open questions are in `s4-round-13-requests.md`.

## Verified

`bunx tsc --noEmit`, `bun run lint` and `bun run build` pass. Interceptor captures (in `~/Downloads/s4-r8/`, not committed): `r13-timebar` (narrow bar, new button image), `r13-rewind-dialog`, `r13-incidents`, `r13-watchlist`, `r13-opportunities`, `r13-how`. The favicon link points to `/icon.png` (200, image/png); `/favicon.ico` is 404.

## Not verified

- The rewind call itself: `POST /api/sim/rewind` is not on `dev`, so confirming the dialog was not exercised (it would 404). The `as_of` move after success is untested.
- Watchlist and Opportunities against real data; only the sample data was seen. The response shape of Opportunities is a guess.
- The full How it works page below the first figure was not captured (the method figure, the tables); only the Seeded section was.
- The favicon in the browser tab (checked the link and the file, not the tab).
- The 16 px sidebar logo is small; it is the size the brief asks for.
