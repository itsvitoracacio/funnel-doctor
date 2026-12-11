# S3 round 9 report

The oracle grade replays to 2026-10-09 on `dev` at 9d704a0 (S2's round 9 included). No code changed.

## Recall per cause

Real catalog, daily ticks from 2026-04-01 to the last tick on 2026-10-08. Stub and live mode agree.

| Cause | Found | Recall | Precision | Check | Proposed after first bad item |
|---|---|---|---|---|---|
| 1a | yes | 1.00 | 1.00 | form_without_mql | 14 days |
| 2b | yes | 1.00 | 1.00 | owner_inactive | 24 days |
| 3a | yes | 1.00 | 1.00 | delivery_failed | 15 days |

- 6 proposals, 3 unscored (accounts without an owner, imports without an alert, prospects routed to the system queue).
- Compared with round 8: 1a now has precision 1.00 (was 0.60) and is proposed after 14 days (was 1). The excluded free-mail submissions no longer count as unworked, so the scope is cleaner, and the cut forms later.
- Live run: LangSmith experiment `oracle-live-real-1a935f1e`. One live investigation fell back to unscoped (2026-08-07, the queue cut, which has no check anyway).
- `tests/test_oracle.py`: 4 passed.

## Not verified

- This is my replay with my own explained set, not S2's `loop.py` end to end.
- I applied migrations 004 and 005 to my local database only. Nothing ran against Neon or Vercel.
