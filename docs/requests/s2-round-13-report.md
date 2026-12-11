# S2 round 13 report

| # | Item | Status |
|---|---|---|
| 1 | Remove auto-resolve; a person's resolve starts the 30 monitoring days and the breach path is the only one | Done |
| 2 | Generic incidents group by step and failure reason | Done |
| 3 | `GET /api/opportunities` | Done; response models wait for the director (see below) |
| 4 | Learning loop untouched | Done |

## 1. No auto-resolve

- `_auto_resolve`, `_recovered` and `QUIET_TO_RESOLVE` are deleted, with the "quiet auto-resolves reopen nothing" branch. `TickResult.incidents_resolved` stays and is always 0, because `SimAdvance` returns it.
- A person's resolve (`POST /api/incidents/{id}/resolve`) now sets `monitoring_until = resolved_at + 30 days` and writes it on the `resolved` event. A seeded incident therefore reads `monitoring`, then `archived` after the window, instead of plain `resolved`.
- Breach path: after a resolve, the first new finding of the same group inside the window opens a `prevention_breach` incident and alerts at once, with no minimum count. While that breach incident is open it keeps taking the group's later findings, even past the window. A finding after the window, with no breach in progress, starts a new regular episode (generic groups need 15 again).
- Tests: `test_round9_breach.py` (resolves through the API; breach opens, the resolved incident takes nothing more, the later findings go to the breach), `test_round13_window.py` (a finding after the window is a new incident, not a breach), `test_round9.py::test_nothing_resolves_on_its_own`, `test_detection.py::test_acknowledge_and_resolve` (`monitoring`, then `archived`).

## 2. Generic grouping

The entity key is `routed:<reason>` for routing and the step alone for the others (`capture`, `mql_created`, `notified`). Replay to 2026-10-08, seeded:

| | Before | After |
|---|---|---|
| Incidents | 6 | 5 |
| Routing, unassigned queue | 2 (INC-001, INC-003) | 1 (INC-001, 102 findings, open since 2026-05-19) |
| Notification | 1, list import only (30 findings) | 1, "Notification keeps failing" (55 findings) |
| 1a, 3a, 2b | 48, 61, 28 | 48, 61, 28 |

`SPEC.md` section 3 table row for the generic entity key is updated. `test_oracle.py` needed no change: it grades learning mode and does not read generic incidents. The rule tests that did change: `test_round9.py` (5 incidents, order, one queue incident, entity keys) and `test_wiring.py`.

## 3. Opportunities

`engine/opportunities.py` is plain code over the trace: the sales activity step passed on an activity and the status step failed, which only happens once the window is over. Weeks are the Monday-start week of the MQL, the same week the weekly report uses; every week from the first to `as_of` is returned, zeros included, with up to 5 samples (earliest first) and the total. At 2026-09-30 the total is 64; the weekly report's `work_logged` is 67, the difference being the last two weeks, whose windows are still open and so are not counted yet. Closed weeks match it exactly (test).

The response models are in `routers/opportunities.py` because `schemas.py` has no model for them. Request: `docs/requests/s2-to-director-opportunities-schema.md`. `docs/openapi.json` and `web/lib/api-types.ts` are regenerated in this PR (the CI contract check requires it); if the models move to `schemas.py` the generated output does not change.

## Verified

- Full replay to 2026-10-08 (seeded): 808 unworked, 32 excluded (`test_round9.py::test_free_mail_never_mqls_after_the_last_free_mail_mql_are_excluded`). 1a, 3a and 2b keep one incident each with 48, 61 and 28 findings.
- `pytest` 231 passed, `ruff` clean.

## Not verified

- No browser, no Neon or Vercel run, no live model or live alert.
- The hosted dev database has not been replayed with this change; it needs the rerun after merge.
- Rewind (S1) was not exercised against the new breach and monitoring rules.
- `Incident.status` reads `monitoring` after a seeded resolve; S4's panel and S5's verify steps that expect `resolved` for seeded incidents were not checked.
