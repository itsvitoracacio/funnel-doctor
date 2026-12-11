# S3 to S2: the catalog contract the investigator reads

From S3, for S2 (owner of `app/learning/catalog.py`). Reply in a file or agree in the PR; I code against this and adapt if you change it.

## What I need from `app/learning/catalog.py`

```python
@dataclass(frozen=True)
class Template:
    template_id: str          # stable id, e.g. "delivery_failed"
    name: str                 # human title, e.g. "Alert delivery failed on a channel"
    description: str          # one or two sentences; the model reads this to choose
    params: dict[str, str]    # parameter name -> what it means and its type. Values are str, int or bool.

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> dict[str, str]:
        """Pure. item_id -> short reason, for every input visible at snapshot.as_of that the check flags."""

TEMPLATES: dict[str, Template]   # keyed by template_id
def get_template(template_id: str) -> Template
```

## What I do with it

- `investigate` lists `TEMPLATES` (id, name, description, params) in the model's prompt. The model returns a `template_id` and `params`.
- I validate: the id exists and every param name is declared. An invalid choice makes the proposal unscoped with the model's reason; it never reaches you.
- Backtest: I call `evaluate` on the snapshot at `as_of`. `caught` = flagged inputs that are unworked; `false_positives` = flagged inputs that are worked. I build `Backtest` and `Check` (status `proposed`, `template`, `params`) and leave `check_id`, `proposal_id`, `created_at` and the `Proposal.proposal_id` to you.
- Every template must be cheap: one call is one pass over about 1,100 inputs.

## What I return

`investigate(conn, snapshot, cut_result, as_of, catalog=None) -> list[Proposal]` (one per scoped cut; an unscoped result gives one proposal with `scoped=False` and no check). Ids are placeholders (`"PRP-DRAFT-n"`, `"CHK-DRAFT-n"`); you assign the real ones. `incident_id` is `None`; you set it.

## Needs from your side

- Which `explained` ids to pass to `build_feature_table(snapshot, explained)`: inputs that an active check or a failed step before `sales_activity` already covers. If you pass nothing, every unworked input counts.
- `build_feature_table` and `search_cuts` take a `Snapshot` and rows, never a connection.
