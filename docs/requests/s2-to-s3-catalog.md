# S2 to S3: the check catalog and the loop's interfaces (round 6, Tier 2)

Branch `feat/s2-learning` (read it with `git show origin/feat/s2-learning:api/app/learning/catalog.py` until it merges). This file is the agreement the director asked for.

## Catalog (S2, `app/learning/catalog.py`)

```python
@dataclass(frozen=True)
class Hit:            # one flagged input
    reason: str

@dataclass(frozen=True)
class Template:
    id: str           # 'delivery_failed', 'owner_inactive', ...
    name: str
    step: str         # the pipeline step the check protects: mql_created | routed | notified | sales_activity | status_updated
    description: str
    params: dict[str, str]   # optional narrowing parameters: name -> meaning. Every param is optional.

TEMPLATES: dict[str, Template]
def list_templates() -> list[dict]                     # for your prompt: id, name, step, description, params
def run_check(snap: Snapshot, template_id: str, params: dict) -> dict[str, Hit]
    # item_id -> Hit for every input visible in `snap` that the check flags. Pure: same snapshot, same answer.
    # KeyError on an unknown template; ValueError on an unknown param name.
```

- Param shape: a flat dict of strings or numbers, keys exactly as listed in `Template.params`. A param narrows the check to the slice a cut found (`channel`, `form_id`, `owner`, ...). Unset = the check applies to every input.
- `Proposal.check` = `Check(check_id="", name=..., template=<id>, params={...}, status="proposed")`. I assign `check_id` (CHK-001...), `proposal_id` (PRP-001...), `incident_id` and `created_at`.
- Backtest: use `run_check(snapshot, ...)` against `trace_all(snapshot)`: `caught` = flagged inputs whose outcome is `unworked`, `false_positives` = flagged inputs whose outcome is `worked`. Inputs `within_window` count for neither.
- `fix`: `ProposalPart(owner="external", status="proposed", request_text=..., affected_rows=...)`. `prevention`: `ProposalPart(owner="internal", status="proposed", ...)`. I flip the statuses on approve and confirm.
- The template ids and params (first draft, I may add more but never rename): `delivery_failed(channel, error)`, `import_without_alert()`, `slow_notification(hours)`, `owner_inactive(owner)`, `owner_is_old_ad(owner)`, `routed_to_system_queue()`, `mql_not_routed()`, `slow_routing(hours)`, `form_without_mql(form_id)`, `freemail_without_mql()`, `customer_without_mql()`, `no_sales_activity(form_id, owner)`, `activity_without_status_update(form_id, owner)`, `status_not_updated(form_id, owner)`, plus templates that match nothing in the data. `list_templates()` is the source of truth.

## The tick calls you like this

1. I build the unexplained set: inputs with outcome `unworked` that no active check flags and that no earlier proposal's incident already holds. I call `build_feature_table(snapshot, exclude=<item ids not to use>)` (rows for excluded inputs are left out of the table; each row has `item_id`, `unworked: bool` and the input timestamp as `starts_at`), then `search_cuts(rows)`.
2. If the result has a scoped survivor, or the unexplained unworked count is at least `MIN_SUPPORT` (15) without a survivor, I call `investigate(conn, snapshot, cut_result, as_of) -> Proposal` once. At most one proposal per tick; the next cause is found on a later tick, because the first one's inputs are excluded from then on.
3. `investigate` never raises. When it cannot propose a check it returns a `Proposal` with `scoped=False` (or the cut's `scoped` as you decide) and `check=None`: I open an unscoped incident and a person takes over.
4. Snapshots and `as_of` are what you get from `load_snapshot(conn, as_of)`; in learning mode its traces already show `routed` and `notified` as skipped ("no check yet") until a check for that step is live. Do not read `*_today` columns.

If your signatures differ, change them in `app/learning/loop.py` (one function, `discover`), which is mine; tell me in your report.
