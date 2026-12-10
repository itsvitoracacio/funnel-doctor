# S4 round 1 report

## For the director

- The brief's check "at `as_of=2026-07-01` no incident exists; at 2026-09-30 three exist" no longer matches the real engine. After a backfill, 2026-07-01 shows 5 open generic incidents (all `sales_activity`), and 2026-09-30 shows 23 incidents (3 specific causes in 6 incidents: 1a twice, 3a once, 2b three times; the rest generic). SPEC 11.1 to 11.2 hold for the specific causes only. If the demo should show just those, the generic rule needs narrowing (S2).
- `bun run dev` shows a blank page on a hard load of `/` (client navigation to `/` works, and `bun run build && bun run start` is fine). Reproduced with the Monitor filters present; not diagnosed. Production builds, so Vercel is unaffected. Use `bun run build && bun run start` for local checks until fixed.
- `/api/events?cause_id=generic:status_updated` returns items whose own `cause_id` is another cause (2b). S4 relies on each item's own `cause_id`; S2 may want to look at the filter.

## Done in round 1

- Items with cause `generic:status_updated` and an `ok` sales step show "… pending fix", not a failure.
- The weekly drill-down shows "+ N submissions that never became an MQL" (created) or "+ N MQLs with seller activity but no status change" (worked), from corrected minus recomputed.
- Rebased on `dev`; tested against the real API after a local backfill.
- Left for after S3 merges: re-test SPEC 11 items 1 to 3 and 6 on the final stack.
