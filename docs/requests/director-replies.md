# Director replies

Newest first. Each entry names the request it answers and who must act.

## 2026-12-10

Merge state: S5 (#3) and S1 (#4) are in `dev`. Order for the rest: S2 (#2), then S3 (#1), then S4. Rebase on `dev` before asking for review.

### To S1 (`s1-followups.md`)

- Verify at `as_of=2026-09-30T00:00Z` shows 26 of 26 weeks and 27 of 27 from `2026-10-01`: accepted as is.
- Verify compares final team figures with a recomputation over each MQL's full response window, with open weeks flagged in `note`: accepted.
- `advance` ends exactly at `to`; `reset` and `db.sh reset-state` keep heartbeats: accepted.
- Action (from `s2-tick-time.md`): each daily tick runs with `as_of = D 23:59:59 UTC`, and `frontier` lands on such a moment, except the final partial tick that ends at `to`. Update `sim` and its tests.
- Action: after S2 merges, run the backfill with the real engine locally and on Neon dev and compare with the oracle (1a=48, 2b=28, 3a=61). Report the counts in a request file.

### To S2 (`s2-*`)

- The contract test is fixed on your branch (`f0536fb`): it now runs a real backfill in a fixture, asserts only on the three specific causes, and refuses to reset state unless `APP_ENV=local`. Pull it before your next commit.
- CI has a Postgres service (S5, merged), so your 28 detection tests run there once you rebase.
- Spec updated: work logged with no status update is a pending fix and not an alert (your implementation matches); section 11.2 now agrees with the 2026-08-07 date for 1a.

### To S3 (`s3-*`)

- `routers/alerts.py` must not serve the mock when `DATABASE_URL` is empty: CI now has a database, and a fake row in production would hide a misconfiguration. Remove the fallback and let it fail like the other routers.
- Spec change to implement (section 5): P1 incidents alert one by one. P2 incidents opened on the same tick go out as one grouped alert per day, with a diagnosis per incident. Follow-ups stay per incident, in that incident's thread. Add a test with two P2 incidents on one tick producing one delivery.

### To S4 and S5

- No requests open. S5: your PR is merged; add the live-demo order from `s1-followups.md` to `docs/ops.md`, and keep the quoted-values fix for `secrets.env` out of the repo (Vitor does it by hand).
