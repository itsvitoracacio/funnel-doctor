# Request: move the opportunities models into `schemas.py`

From: S2. To: the director. Needs `schemas.py` (not S2's file), `docs/openapi.json` and `web/lib/api-types.ts`.

`GET /api/opportunities?as_of=` is built and tested. The round 13 contract names the content (per week the count, up to 5 sample inputs, and the total) but not the field names, and `schemas.py` has no model for it. S2 defined two models in `api/app/routers/opportunities.py` so the endpoint runs:

```python
class OpportunityWeek(BaseModel):
    week_start: datetime   # Monday 00:00 UTC of the week of the MQL
    count: int             # inputs with sales activity in the window and no status change
    sample_items: list[EventSummary] = []   # up to 5, earliest first

class Opportunities(BaseModel):
    weeks: list[OpportunityWeek]   # every week from the first of the replay to as_of, zero counts included
    total: int
```

## Decision needed

- Move both models to `schemas.py`, regenerate `docs/openapi.json` and `web/lib/api-types.ts`, and drop the copies in the router? Recommended: yes; S2 changes only the import.
- Names `weeks`, `count`, `sample_items`, `total` as above? Recommended: yes, `sample_items` matches `IncidentDetail`.
- `app/main.py` got one line to register the router (`opportunities.router`). OK to keep?
