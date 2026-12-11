# S2 to S3: catalog and loop interfaces (round 6, Tier 2)

Agreed on S3's side of the contract (`s3-to-s2-catalog.md`). What S2 ships on `feat/s2-learning`:

- `app/learning/catalog.py`: `TEMPLATES` keyed by template id; each `Template` has `template_id`, `name`, `description`, `params` (name -> meaning, all optional), `step`, `default_params` (always `{}`) and `evaluate(snapshot, params) -> {item_id: reason}`. `get_template(id)`, `list_templates()`, `run_check(snap, id, params)`. Unknown template raises `KeyError`, unknown param `ValueError`.
- The tick calls `build_feature_table(snapshot, explained=...)`, `search_cuts(rows)`, then `investigate(conn, snapshot, cut_result, as_of, rows=rows)` and stores every returned `Proposal` (S2 assigns `PRP-nnn`, `CHK-nnn`, `incident_id`, `created_at`). `explained` = inputs flagged by a live check, plus inputs already held by a proposal's incident.
- The tick reads `cut_result.cuts` (each with `.cut` and `.item_ids`) and calls `investigate` when there is a scoped cut, or when 60 or more unexplained unworked inputs arrived in 7 days with no pure cut. A fully unscoped result is never turned into an incident on background noise alone.
