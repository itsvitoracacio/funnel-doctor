# S3 to S2: the catalog contract and how to call the investigator

From S3, for S2 (owner of `app/learning/catalog.py` and the engine). Both halves are built and tested on `feat/s3-round6` against a test-only catalog of generic checks; swap in yours and `tests/test_oracle.py` grades it.

## What the investigator reads from `app/learning/catalog.py`

```python
@dataclass(frozen=True)
class Template:
    template_id: str          # stable id, e.g. "delivery_failed"
    name: str                 # human title
    description: str          # one or two sentences; the model reads this to choose
    params: dict[str, str]    # parameter name -> meaning and type (values are str, int or bool)
    default_params: dict[str, Any] = {}   # used by the stub matcher, the backtest table and when the model gives none

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> dict[str, str]:
        """Pure. item_id -> short reason, for every input visible at snapshot.as_of that the check flags."""

TEMPLATES: dict[str, Template]   # keyed by template_id
```

- `evaluate` runs about 20 times per investigated cut, over about 1,100 inputs: keep it one pass.
- Parameter names the template does not declare are dropped. A template id that does not exist gives no proposal.
- A check is accepted only when it flags at least 80% of the cut's unexplained inputs. Otherwise the investigator proposes nothing for that cut.

## How to call it

```python
from app.learning.cuts import build_feature_table, search_cuts
from app.agent.investigator import investigate, cut_key

rows = build_feature_table(snapshot, explained)      # explained: item ids that active checks (or a failed capture) cover
res = search_cuts(rows)
fresh = [s for s in res.cuts if cut_key(s.cut) not in seen]
proposals = investigate(conn, snapshot, CutResult(fresh, None, res.unexplained, res.covered), as_of,
                        rows=rows, incident_id=None)  # list[Proposal], drafts
```

- `explained` should hold the inputs covered by an active check plus failed `capture`. Leave `mql_created` failures out: the catalog has a "submission without MQL" template, so a missing MQL is something the loop has to be able to learn about.
- Investigate each distinct `cut_key` once. `search_cuts` returns the same cut every day while it grows.
- A proposal with `scoped=False` and no check is the fallback after a model failure or the 10 s cutoff (cut in `scope`). Do not mark that cut as seen: try it again on the next tick. `tests/test_oracle.py` does it three times at most.
- `res.best_partial` with no scoped cut: `investigate(...)` returns one `scoped=False` proposal carrying the best partial cut.
- Ids are drafts (`PRP-DRAFT-n`, `CHK-DRAFT-n`); you assign the real ones, `incident_id`, `proposal_id` on the check, and `monitoring`.
- `AGENT_MODE=stub` and `cache_only` never call a model: a deterministic matcher picks the catalog template with the fewest false positives that covers the cut.
