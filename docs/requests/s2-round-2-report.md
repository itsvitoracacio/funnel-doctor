# S2 round 2 report

Branch `feat/s2-wiring`, PR into `dev`. Backfill 2026-04-01 to 2026-10-01 with `AGENT_MODE=stub`, `DELIVERY_MODE=dry_run`, through `POST /api/sim/advance {to: 2026-10-01, deliver: false}` (183 ticks).

## What changed

- `run_tick` commits the detection state before the first alert, then after every `dispatch` and `dispatch_batch`. A failure after a send can no longer roll back its delivery row. It takes a `commit` argument (default true); tests that roll back pass `commit=False`.
- Priority: an incident is P1 when any finding is a P1 item. P1 `opened` alerts go through `dispatch`, one per incident. The tick's P2 `opened` incidents go through one `dispatch_batch`. SLA-breach and resolved alerts stay per incident through `dispatch`.
- Generic rule: opens at 15 findings for one entity in 7 days (was 3).
- `GET /api/events?cause_id=generic:*` matches only the input's first failed step. This applies to every cause id, so `2b` and `3a` also list only inputs whose first failed step has that cause. Counts are unchanged: 48, 28 and 61.

## Counts

- Oracle: 1a=48, 2b=28, 3a=61, matching `rc.flag_long`.
- Incidents opened over the backfill: 8, six specific and two generic.
- Open incidents by date (`GET /api/incidents?as_of=<day>T23:59:59Z`):

| Date | Open | Open generic | Open specific |
|---|---|---|---|
| 2026-07-01 | 0 | 0 | none |
| 2026-08-06 | 0 | 0 | none |
| 2026-08-07 | 1 | 0 | 1a |
| 2026-08-19 | 3 | 0 | 1a, 1a, 3a |
| 2026-09-02 | 5 | 0 | 1a, 1a, 2b, 2b, 3a |
| 2026-09-30 | 6 | 0 | 1a, 1a, 2b, 2b, 2b, 3a |

- Alert batches. Days with an `opened` alert:
  - 2026-05-19: 2 incidents, **1 grouped batch** (the only multi-incident batch).
  - 2026-08-07: 1a `frm_demo_v2` (P1), sent alone.
  - 2026-08-11: 1a `frm_contact_v2` (P2), a batch of one, sent as a single alert.
  - 2026-08-18: 3a (P1), sent alone.
  - 2026-09-01: 2b NA-03 (P1) sent alone, 2b APAC-02 (P2) a batch of one.
  - 2026-09-03: 2b NA-02 (P2), a batch of one.

## The generic threshold

Peak 7-day findings per generic entity, over the whole window:

| Threshold | Generic incidents in total | Open at 07-01 | Open at 09-30 |
|---|---|---|---|
| 3 (before) | 17 | 5 | 3 |
| 10 | 5 | 2 | 2 |
| 15 | 2 | 0 | 0 |
| 56 or more | 0 | 0 | 0 |

- The generic failures that remain a trickle (4 or 5 a day on the newsletter and gated-content forms) never reach 15 in a week. They are failures the sales team owns, and they stay visible as failed inputs on the events page.
- I chose 15 because it separates bursts from the trickle and keeps the rule alive. The two incidents it still opens are real bursts on 2026-05-19: 55 list-import MQLs with no alert, and 22 routed to the unassigned queue. Both resolve on 05-26.
- The brief says no incident of any kind before 08-07. Both May incidents are resolved well before then, so no as_of from 05-27 to 08-06 shows an open one. They do appear in the resolved history of the list, which the first table row shows as 2 incidents in total at 07-01.
- Making that list empty needs a threshold of 56 or more, which disables the generic rule entirely. Say so if you want that; it is one constant, `GENERIC_MIN_FINDINGS` in `engine/runner.py`. SPEC section 3 still says 3 and needs the new number.

## Verification

- `uv run pytest -q`: 120 passed. `ruff check` and `ruff format --check` are clean.
- New `tests/test_wiring.py` (5 tests, fake dispatchers, real commits, a second connection as witness):
  - P1 alone.
  - One batch for the P2 incidents of a tick.
  - Follow-ups per incident.
  - Each dispatch is visible to another connection before the next one runs (disabling the commits makes this test fail).
  - A raising dispatch does not stop the tick and records `alert_failed`.
- New test in `test_detection.py` for the `generic:status_updated` filter.
- Not verified: no live Slack or email send (S3's step), no browser check, not run against Neon.
- Known limit: an `sla_breach` event is committed before its alert goes out, so a crash between the two skips that one alert. Opened and resolved alerts are not affected.
