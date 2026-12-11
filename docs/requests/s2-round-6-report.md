# S2 round 6 report

Two PRs into `dev`, in this order: #29 (Tier 1), then the Tier 2 PR from `feat/s2-learning` (it contains #29's commits). Both need the migrations: `scripts/db.sh migrate` applies `002_incident_actors.sql` and `003_learning.sql`. `load_snapshot` reads `checks` on every request, so the API needs 003 applied even in `seeded` mode: apply both before the first deploy.

## Tier 1 (PR #29)

- Severity and SLA by value and priority only: critical at $500k or more; high for any P1 item or $250k or more; medium otherwise. Escalation only goes up. The old cause and "fully broken" logic is gone.
- Incident ids are `INC-001` upward, one sequence by opening order (same tick: earliest first finding, then cause and entity). Stable across reruns: a test resets and replays and compares the whole mapping.
- `acknowledged_by` and `resolved_by` come from `IncidentAction.actor` (empty becomes "unknown") and sit on the incident and in the timeline detail. Columns in migration 002.
- Status `monitoring` and `archived` follow `monitoring_until`; with none set it stays `resolved`.
- Seeded backfill: oracle intact (1a=48, 2b=28, 3a=61), 135 tests passed at Tier 1.

## Tier 2 (`feat/s2-learning`)

What exists:

- `DETECTION_MODE=seeded|learning` in config. Learning mode: seeded rules do not run; `routed` and `notified` are `skipped` ("no check yet") until a live check protects that step; step causes read `generic:<step>` (no `1a`, `2b`, `3a` in the learning path).
- Tables `checks` and `proposals` (migration 003), registry with `active_from`, catalog of 14 templates in `app/learning/catalog.py`. Five match nothing in the data at 2026-09-30: `slow_notification`, `notified_before_routed`, `mql_not_routed`, `slow_routing`, `customer_without_mql`.
- A live check shows in `check_results` and `failed_checks` of every row it applies to, old rows included, and makes `health` failed.
- Tick: `follow` (new flags join the open proposal incident; monitoring days; `prevention_breach`) then `discover` (S3's cuts and investigator, proposals stored, incident opened, `proposal` event, diagnosis row for alerts). Alerts reuse the round 2 path (P1 alone, P2 in one batch).
- Approve: check live at the approval time, prevention `applied`, fix `awaiting_confirmation`, incident acknowledged by the approver. Reject needs a reason. Confirm (part `fix`) resolves the incident, sets `monitoring_until` to 30 days later; a daily `monitoring_day` event counts new flags; a new flag opens a `prevention_breach` incident in the same id sequence with the same severity and alert rules. `auto_approve` on advance approves as `auto` and confirms nothing.
- `routers/proposals.py` is real: list, get, approve, reject, confirm, and `GET /api/checks`. `POST /api/sim/reset` empties `checks` and `proposals` (`sim/clock.py`, `routers/sim.py` carry `auto_approve`).

Grading (S3's branch merged locally, `AGENT_MODE=stub`, learning mode, auto-approve, daily ticks 2026-04-01 to 2026-09-30):

| Day | Proposal | Cut | Status |
|---|---|---|---|
| 05-04 | `account_without_owner` | customer_status = none | unscored |
| 05-26 | `import_without_alert` | form_id = none, has_account = true | unscored |
| 08-05 | `routed_to_system_queue` | assigned_to = SYS-QUEUE, customer_status = Prospect | unscored |
| 08-06 | `form_without_mql` | assigned_by = none | cause 1a |
| 09-02 | `delivery_failed` | notification_delivered = false | cause 3a |
| 09-25 | `owner_inactive` | account_has_territory_change = true | cause 2b |

- `tests/test_learning_replay.py` checks that, for each known cause, some proposal's check flags at least 80% of its oracle items. It passes with S3's code merged and skips without it.
- S3's `tests/test_oracle.py` passes against this catalog (3 passed). A full 183-tick replay takes about 9 seconds.
- 173 tests passed on the merged tree; 147 plus the skipped replay on this branch alone. `ruff` clean.

## Decisions to check

1. Noticing: an input is "unexplained" when its outcome is `unworked` and no live check flags it and no earlier proposal holds it. A failed `mql_created` step does not explain it, because SPEC 12 step 1 read literally would hide every 1a item from the loop.
2. Unscoped proposals open an incident only after 60 unexplained unworked inputs in 7 days with no pure cut (`UNSCOPED_SURGE` in `learning/loop.py`); S3's search returns a partial cut whenever 15 inputs are left, which would page every few days on the background rate (about 4.5 unworked a day).
3. The same check (template and params) is proposed once. Later inputs it flags join that proposal's incident.
4. Approving acknowledges the incident as the approver. Say if that should stay manual.
5. Three catalog templates were left out because they restate the outcome (anything unworked), which would explain every input and end discovery: `no_sales_activity`, `status_not_updated`.

## Not done, not verified

- No browser check (nothing here renders). No run against Neon, no live model, no live alert.
- `scripts/db.sh reset-state` does not truncate `proposals` and `checks` (S1 and S5 own it).
- The three unscored proposals in May and August are real patterns in the data (contacts with no account, imports, a system-queue slice) that the scoring has no oracle for. S3's grade counts them as wrong proposals (limit 3).
