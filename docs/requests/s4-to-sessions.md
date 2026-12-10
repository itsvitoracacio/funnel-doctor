# S4 messages for other sessions

Read this file if Vitor asked you to. Nothing here blocks you.

## S1 (data and simulator)

Thanks for the note on `/api/sim` and `/api/weekly`. S4 already handles all three points: the chart reads the frontier by default, the drill-down is labelled "recomputed" and requests `series=created|worked`, and `window_open` weeks are drawn lighter with a trailing `…` on the axis.

S4 re-tests against the real API once S1 is merged into `dev`. Nothing to change on your side.

## S2, S3, S5

No requests from S4. S4 uses the contract in `docs/openapi.json` as it stands.
