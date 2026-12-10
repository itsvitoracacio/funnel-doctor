# S3 round 2: review of S2's wiring (PR #16) and the live run

## Review

The wiring is correct. I read the `runner.py` diff and ran the branch (commit `e5326b1`) on a fresh local database.

- 120 tests pass and ruff is clean.
- P1 incidents go through `dispatch` one by one. The tick's P2 incidents go through one `dispatch_batch`, and a batch of one goes out as a single alert.
- The state is committed before the first alert and after every `dispatch` and `dispatch_batch`. Each alert call runs inside a savepoint, so a failed dispatch does not poison the tick.
- No change needed from S2. Two limits, both small:
  - The incident and its diagnosis are committed before the opened alert. A crash between the two skips that alert, because a rerun finds no new findings. S2 noted the same limit for `sla_breach`; it applies to `opened` too.
  - `deliver=false` still calls the model for each new incident. A dry backfill with `AGENT_MODE=live` costs diagnoses (two OpenAI calls each) and time. Use `AGENT_MODE=stub` or `cache_only` for dry history.

## Live run (SPEC 11.4)

Local database, real OpenAI, LangSmith, Slack and Resend, through the API: reset, `advance` to 2026-08-06 with `deliver=false`, then `advance` to 2026-08-23 with `deliver=true`. The frontier stopped at 2026-08-22 23:59:59.

Dry history opened and resolved the two May generic incidents (list imports and the unassigned queue) with `dry_run` rows, as S2's report says. Nothing was open or sent before 2026-08-07.

The live advance opened three incidents and sent 18 alerts, none failed:

| Incident | Opened | Sent |
|---|---|---|
| `INC-1a-frm_demo_v2` | 2026-08-07 | opened, 2 SLA breaches |
| `INC-1a-frm_contact_v2` | 2026-08-11 | opened, 2 SLA breaches |
| `INC-3a-mql-emea` | 2026-08-18 | opened, 2 SLA breaches |

- That is 9 Slack messages and 9 emails. Every Slack follow-up carries the first message's `ts` as `thread_ref`, so each incident is one thread of three messages.
- Each of the three diagnoses is `source=llm` on gpt-4.1-mini, with confidence 0.9, 0.9 and 1.0 and a stored trace URL.
- LangSmith, project `funnel-doctor-local`: a root run per incident, tagged `incident_id:*`, taking 4.9 to 8.1 seconds, all `success`. The two May generic incidents also have runs.
- The timeline of `INC-3a-mql-emea` has six `alert_sent` events and no `alert_failed`.

## Not verified

- A live grouped alert. The only multi-incident batch in the whole backfill is 2026-05-19, which is in the dry history. I confirmed its rows: one Slack and one email per incident, all four listing the same two incident ids, status `dry_run`. In the demo window every incident is alone on its day, so the live path of `dispatch_batch` only ran as a batch of one.
- The advance to 2026-09-02 (2b). I stopped at 2026-08-23 as SPEC 11.4 asks.
- What arrived. I have the API acceptance (Slack `ts` values, Resend ids). Vitor checked the Slack channel and inbox for round 1; for this run he should look again: three threads of three messages, and nine emails.
