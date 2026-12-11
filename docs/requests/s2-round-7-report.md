# S2 round 7 report

All five items done. Tests: `api/tests/test_round7.py` (13). Full suite and ruff clean. Not checked: browser, Neon, live model (nothing here renders).

## 1. `EventSummary.incident_ids`: done

Every row on list and detail carries all incidents whose findings include it, any status (archived too), in opening order. `incident_id` still holds the one that explains the verdict.

## 2. Decisions per `part`: done

- `approve`/`reject` with `part=prevention|fix` decide only that part. Null `part` decides both, as before.
- Prevention approve applies the check at the approval time. Fix approve moves the fix to `awaiting_confirmation` and does not touch the check. Either approve acknowledges the incident.
- Prevention reject retires the check. Reject always needs a reason (422 without).
- Proposal `status` stays `proposed` while any part waits. It becomes `approved` when every part is decided and at least one was approved, `rejected` when all were rejected. `decided_by`, `decided_at` and `reject_reason` come from the latest decision.
- Deciding a part twice returns 409. A part the proposal does not have returns 409. `confirm` requires only that the fix was approved.
- Time travel holds per part: each decision shows only from its own moment.
- Decisions live in `proposals.body.decisions`; no migration.

## 3. Full affected count: done

`affected_count` on `GET /api/incidents/{id}` is the count of all findings at `as_of`; `sample_items` stays at 10. Test: 10 items beside the full count.

## 4. Noun step labels: done

Step labels are Capture, MQL creation, Routing, Notification, Sales activity, Status update. They reach `StepResult.label`, reasons, incident titles and alert text. Step ids are unchanged. `mock.py` (not mine) still has the old labels.
