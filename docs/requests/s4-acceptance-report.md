# S4 acceptance report (round 4)

Environment: local Postgres, `dev` HEAD (056ff85) plus one UI fix, API under `uvicorn` (no reload) with `AGENT_MODE=stub` and `DELIVERY_MODE=dry_run`, web as `next build` plus `next start`, real Chrome (Interceptor Test profile). Pixel captures live in the session's scratchpad `acc/` folder (not committed).

| SPEC 11 | Result | Evidence |
|---|---|---|
| 1. Incidents at 2026-09-30 | PASS | 6 open: 1a frm_demo_v2 28 + frm_contact_v2 20 (= 48), 3a 61, 2b 8 + 10 + 10 (= 28). |
| 2. Time travel | PASS | 08-05 none open (page says "no open incidents"); 08-10 1a; 08-19 1a x2 + 3a; 09-02 + 2b x2 (third 2b opens 09-03). |
| 3. Input detail | PASS | S01105: six steps; failed step 4 shows expected, observed, reason "Slack rejected the alert ... channel_not_found" and its lookups (filter and result). |
| 4. Live-demo order | PASS | Reset, dry history to 08-06 (Incidents page empty), then the top-bar advance to 08-23 with `deliver` ticked, API started with the Slack and Resend variables unset and `DELIVERY_MODE=dry_run`: 18 `dry_run` rows (slack + email each): 1a frm_demo_v2 opened 08-07 and breached 08-08 and 08-09; 1a frm_contact_v2 opened 08-11, breached 08-12 and 08-13; 3a opened 08-18, breached 08-19 and 08-20. Nothing sent. |
| 5. LangSmith traces | COVERED BY S3 | Not testable locally (stub agent); S3's live run (PR #17) showed a run per incident tagged with its incident id. |
| 6. Weekly | PASS | Three series, "0 diffs in 54 checks", bar click lists the MQL rows, corrected week 2026-08-17 = 38 / 4. |
| Controls | PASS | Play steps one day per ~0.9 s (08-04 to 08-16 in ~11 s; incidents appear as their dates pass) and pauses. Advance (System page, deliver off) moved the frontier to 08-06 then 09-30. Reset empties and returns to 04-01. Acknowledge then Resolve on INC-3a-mql-emea set both timestamps and the page showed "acknowledged" then "resolved". |

## Defects found

- Fixed: the Incidents page printed an empty table header under "no open incidents". It now shows only the message.
- Fixed: a long run of identical timeline entries ("updated" x30) now shows as one line ("updated x30 until ..."). The repeated `updated` entries come from S2's engine; the page now hides the noise.
- Dry history (`deliver=false`) still writes `dry_run` delivery rows (14 by 08-06 for the two May incidents, 50 by 09-30). They count as already sent, as `docs/ops.md` says: reset before the live run.

## Not covered

Deployed-URL screenshots (blocked on the deploy limit); `bun run dev` blank page on a hard load of `/` (production build is fine).
