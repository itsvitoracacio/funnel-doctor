# S3 round 8 report

Both items done. Branch `feat/s3-round8`.

## 1. Structural cuts beat attribute cuts on ties

- Rule: when two cuts have the same purity and the same support, the one on a structural feature wins. Order is now purity (two decimals), support, structural, fewer conditions, then name.
- Structural features: `has_account`, `account_has_territory_change`, `owner_inactive_at_assignment`, `owner_is_old_ad`. They say whether a link or record exists. Attribute columns (`customer_status`, `fit_tier`, `form_id`, `mql_source` and so on) hold a value.
- Not structural: `notification_delivered`. I tried it, and a 77-row import cut then outranked the form cut and 1a was matched to the wrong proposal. It describes an outcome, not a missing record.
- Test: `test_structural_cut_beats_attribute_cut_on_a_tie` in `api/tests/test_cuts.py`. `has_account = false` and `customer_status = none` hold the same rows; the first wins and the second stays in `alternatives`. The test fails without the change (alphabetical order put `customer_status` first).
- Where: `STRUCTURAL` and `_rank` in `api/app/learning/cuts.py`.

## Oracle grade after the change

Real catalog, daily ticks 2026-04-01 to 2026-10-01, stub mode, `oracle_eval.py`.

| Cause | Found | Recall | Precision | Check | Proposed after first bad item |
|---|---|---|---|---|---|
| 1a | yes | 1.00 | 0.60 | form_without_mql | 1 day |
| 2b | yes | 1.00 | 1.00 | owner_inactive | 24 days |
| 3a | yes | 1.00 | 1.00 | delivery_failed | 15 days |

- 6 proposals, 3 unscored (same as round 6).
- The first proposal's scope is now `has_account = false` (was `customer_status = none`).
- Live mode was not re-run. The change is in the search, which stub and live share.

## 2. Meanings for S4, to use verbatim

Fields are on `Cut` in `schemas.py`. "Unexplained input" means a form submission or list import that was never worked and that no earlier check or step already accounts for.

### Support (`Cut.support`)
- The number of unexplained inputs that match the cut's conditions.
- Shown with its base: `support` of `total`, where `total` counts every input that matches the conditions since `starts_at`, worked or not.

### Purity (`Cut.purity`)
- The share of inputs matching the cut that were never worked, `support / total`.
- 1.00 means every matching input was missed; the search only keeps cuts at 0.95 or above.

### Chance matches (`Cut.chance_matches`)
- How many equally clean cuts the search finds when I shuffle which inputs count as unworked, averaged as a median over 20 shuffles.
- 0 means this cut is unlikely to be luck; a high number means a cut that clean shows up in random data too.

### Runner-up ranking (`Proposal.alternatives`, a list of `Cut`)
- Runner-ups are other cuts that also passed the purity and support bar in the same round; the list is capped at 5 and sorted best first.
- A cut ranks lower when it is less pure, then when it matches fewer unexplained inputs, then when it uses an attribute (such as status) where the winner uses a structural fact (such as no account), then when it needs more conditions.
