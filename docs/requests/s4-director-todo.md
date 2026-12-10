# S4 hand-off to the director

Things Vitor should do or decide after S4's build session. S4 itself wrote no contract changes.

## State

- `feat/s4-web` has one local commit (`c1d8231`): all seven views under `web/`. Lint and build pass. Not pushed, no PR.
- Browser verification (screenshots at 1280 px and phone width, minimalist and monospace judgement, interaction checks) is pending: Interceptor was not connected to a browser.

## For Vitor, in order

1. Connect Interceptor (see `docs/requests/s4-interceptor-setup.md`), then tell S4 to continue. S4 takes the screenshots and fixes what looks wrong.
2. Approve the push of `feat/s4-web` and the PR into `dev` (screenshots in the description). S4 does not push without a yes.
3. When S1, S2 and S3 are merged into `dev`: tell S4 to rebase and re-test. Locally this needs one advance: `POST /api/sim/advance {"to": "2026-10-01T00:00:00Z", "deliver": false}`. Check the weekly drill-down, which is empty on the mock, and the demo script in SPEC section 11 (items 1 to 3 and 6).
4. Before the presentation: decide whether `deliver` stays unticked on the top bar (it is off by default so a click cannot send real alerts).

## Known gaps for the director to track

- The drill-down lists recomputed MQLs only; the extra bars in the corrected series (never-MQL submissions, work without a status change) have no row to show. If the demo needs them listed, that is an API change (`schemas.py`), not an S4 change.
- Incident acknowledge and resolve act at the simulation frontier, not at the viewed `as_of`. The incident page says so when `as_of` is set.
