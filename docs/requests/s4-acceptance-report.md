# S4 acceptance report (round 4)

Environment: local Postgres, `dev` HEAD (056ff85) plus one UI fix, API under `uvicorn` (no reload) with `AGENT_MODE=stub` and `DELIVERY_MODE=dry_run`, web as `next build` plus `next start`, real Chrome (Interceptor Test profile). Pixel captures live in the session's scratchpad `acc/` folder (not committed).

| SPEC 11 | Result | Evidence |
|---|---|---|
| 1. Incidents at 2026-09-30 | PASS | 6 open: 1a frm_demo_v2 28 + frm_contact_v2 20 (= 48), 3a 61, 2b 8 + 10 + 10 (= 28). |
| 2. Time travel | PASS | 08-05 none open (page says "no open incidents"); 08-10 1a; 08-19 1a x2 + 3a; 09-02 + 2b x2 (third 2b opens 09-03). |
| 3. Input detail | PASS | S01105: six steps; failed step 4 shows expected, observed, reason "Slack rejected the alert ... channel_not_found" and its lookups (filter and result). |
| 4. Live-demo order | PARTIAL | Reset (System page) and dry history to 2026-08-06 pass; Incidents page empty at 08-06. The live advance to 08-23 with the `deliver` box ticked was **not run**: see below. |
| 5. LangSmith traces | NOT TESTABLE | Needs `AGENT_MODE=live` and keys; local run is stub. S3 reported traces in round 3. |
| 6. Weekly | PASS | Three series, "0 diffs in 54 checks", bar click lists the MQL rows, corrected week 2026-08-17 = 38 / 4. |
| Controls | PASS | Play steps one day per ~0.9 s (08-04 to 08-16 in ~11 s; incidents appear as their dates pass) and pauses. Advance (System page, deliver off) moved the frontier to 08-06 then 09-30. Reset empties and returns to 04-01. Acknowledge then Resolve on INC-3a-mql-emea set both timestamps and the page showed "acknowledged" then "resolved". |

## Why item 4 is partial

The live advance needs the `deliver` box ticked. The API process holds real Slack and Resend credentials in its environment, and only `DELIVERY_MODE=dry_run` stops them being used. The permission check blocked the action as a possible real send, so I stopped there. Vitor's go-ahead is needed to run it. After it, I check that 1a (08-07, alone), the 1a contact form (08-11, batch of one), 3a (08-18, alone) and their SLA-breach follow-ups appear as `dry_run` rows. To make it impossible to send, S4 can unset the Slack and Resend variables for the API process first.

## Defects found

- Fixed: the Incidents page printed an empty table header under "no open incidents". It now shows only the message.
- For S2 (not S4's file): a resolved incident's timeline holds ~30 identical `updated` entries between the SLA breaches and the acknowledge. The timeline reads as noise on the incident page.
- Dry history (`deliver=false`) still writes `dry_run` delivery rows (14 by 08-06 for the two May incidents, 50 by 09-30). They count as already sent, as `docs/ops.md` says: reset before the live run.

## Not covered

Deployed-URL screenshots (blocked on the deploy limit); `bun run dev` blank page on a hard load of `/` (production build is fine).
