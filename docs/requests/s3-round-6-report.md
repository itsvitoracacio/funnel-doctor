# S3 round 6 report: the investigator and the grade

Branch `feat/s3-round6`, Tier 2 only. Tests, ruff and the openapi diff pass; nothing in `schemas.py`, `interface.py`, `engine/` or `pipeline/` changed.

## Built

- `app/learning/cuts.py`: `build_feature_table(snapshot, explained)` and `search_cuts(rows, min_support=15, purity=0.95, max_conditions=2, shuffles=20) -> CutResult`, as SPEC 12 step 2. Rows are bitsets, so the search over 1,187 inputs takes 0.06 s. Cuts are ranked cleanest first, then widest. `cut_item_ids` returns the inputs inside a cut.
- `app/agent/investigator.py`: `investigate(conn, snapshot, cut_result, as_of, rows=, catalog=, incident_id=) -> list[Proposal]`. A LangGraph graph with the model's lookups (the five read-only tools plus `try_check`, all clamped to `as_of`), then a deterministic assembly: the check is validated, backtested and accepted only if it flags at least 80% of the cut. Every live call is traced with tags `proposal`, `incident_id:*`, `env:*`.
- `app/agent/oracle.py`: `replay` (daily learning-mode ticks with auto-approve) and `grade`. `scripts/oracle_eval.py` runs both and writes the experiment to LangSmith.
- Tests: `test_cuts.py` (synthetic rows, including a case only a two-condition cut explains and one with nothing to find), `test_investigator.py`, `test_oracle.py`.
- Contract with S2: `docs/requests/s3-to-s2-catalog.md`.

## Grade, 2026-04-01 to 2026-10-01, daily ticks, S2's catalog

`tests/test_oracle.py` runs against `app.learning.catalog` (16 templates) on the real tables. The stub matcher and the live model give the same result (LangSmith experiment `oracle-live-real-9c0d4c94` on dataset `funnel-doctor-oracle`).

| Cause | Found | Recall | Precision | Check chosen | Proposed after the first bad item |
|---|---|---|---|---|---|
| 1a | yes | 1.00 | 0.60 | form without MQL | 1 day |
| 2b | yes | 1.00 | 1.00 | owner inactive | 24 days |
| 3a | yes | 1.00 | 1.00 | delivery failed | 15 days |

- Proposals: 6. Three are beyond the three causes and unscored: accounts without an owner (from 2026-05-04), list imports with no alert (2026-05-26) and routing to the system queue for prospects (2026-08-05).
- Slices that sales leaves alone by policy (customers) produced no proposal.
- Live: the replay takes 57 to 64 s; investigations in LangSmith project `funnel-doctor-local` took a median of 7.6 s and at most 10.6 s. The cutoff is 12 s.
- The lag for 2b and 3a comes from `MIN_SUPPORT=15`: the cut cannot exist before 15 unexplained inputs do.

## Not verified

- S2's engine path (`app/learning/loop.py`): the grade is my replay, with my own `explained` (failed `capture` plus active checks). Run the same grade through the loop when S2 has it end to end.
- A live investigation takes 5 to 10 s; a timeout gives an unscoped proposal and the replay retries that slice on the next ticks, up to three times.
- Precision of 1a is 0.60 because the slice `assigned_by = none` also holds 25 imports without alerts.
- Not run against Neon or Vercel, per the round rules.
