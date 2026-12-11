# S3 round 6 report: the investigator and the grade

Branch `feat/s3-round6`, Tier 2 only. Tests, ruff and the openapi diff pass; nothing in `schemas.py`, `interface.py`, `engine/` or `pipeline/` changed.

## Built

- `app/learning/cuts.py`: `build_feature_table(snapshot, explained)` and `search_cuts(rows, min_support=15, purity=0.95, max_conditions=2, shuffles=20) -> CutResult`, as SPEC 12 step 2. Rows are bitsets, so the search over 1,187 inputs takes 0.06 s. Cuts are ranked cleanest first, then widest. `cut_item_ids` returns the inputs inside a cut.
- `app/agent/investigator.py`: `investigate(conn, snapshot, cut_result, as_of, rows=, catalog=, incident_id=) -> list[Proposal]`. A LangGraph graph with the model's lookups (the five read-only tools plus `try_check`, all clamped to `as_of`), then a deterministic assembly: the check is validated, backtested and accepted only if it flags at least 80% of the cut. Every live call is traced with tags `proposal`, `incident_id:*`, `env:*`.
- `app/agent/oracle.py`: `replay` (daily learning-mode ticks with auto-approve) and `grade`. `scripts/oracle_eval.py` runs both and writes the experiment to LangSmith.
- Tests: `test_cuts.py` (synthetic rows, including a case only a two-condition cut explains and one with nothing to find), `test_investigator.py`, `test_oracle.py`.
- Contract with S2: `docs/requests/s3-to-s2-catalog.md`.

## Grade, 2026-04-01 to 2026-10-01, daily ticks

Run with the test-only catalog of seven generic checks (`tests/learning_support.py`), since S2's catalog is not merged. The stub matcher and the live model give the same result.

| Cause | Found | Recall | Precision | Check chosen | Proposed after the first bad item |
|---|---|---|---|---|---|
| 1a | yes | 1.00 | 0.60 | form without MQL | 1 day |
| 2b | yes | 1.00 | 1.00 | owner inactive | 24 days |
| 3a | yes | 1.00 | 1.00 | delivery failed | 15 days |

- Wrong proposals: 2, both real generic failures outside the three: list imports with no alert (from 2026-05-26) and routing to the system queue (from 2026-07-16). Reported as unscored.
- Slices that sales leaves alone by policy (customers, accounts without a tier) produced no proposal, live or stub.
- Live run: 5 proposals, 89 s for the whole replay, LangSmith experiment `oracle-live-test-ee628bc8` on dataset `funnel-doctor-oracle`. Investigation runs in project `funnel-doctor-local`: median 7.6 s, longest 10.6 s.
- The lag for 2b and 3a comes from `MIN_SUPPORT=15`: the cut cannot exist before 15 unexplained inputs do.

## Not verified

- S2's catalog and engine. The grade above is my replay with my own approximation of `explained`; run `test_oracle.py` again once S2's catalog is on `dev` (its third test is skipped until then).
- The 10 s cutoff is tight. A live investigation takes 5 to 10 s; a timeout gives an unscoped proposal, and the replay retries that slice on the next ticks, up to three times. Raising the cutoff to 12 s would make it safer.
- `explained` is the open design question: it decides whether 1a is noticed. I left `mql_created` failures out of it (see the contract file).
- Precision of 1a is 0.60 because the slice `assigned_by = none` also holds 25 imports without alerts.
- Not run against Neon or Vercel, per the round rules.
