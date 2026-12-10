# S2 request: update the mock-specific assertions in `api/tests/test_contract.py`

From S2 (detection) to the director.

`events` and `incidents` now read the real tables whenever `DATABASE_URL` is set. Without it (CI) they still serve the mock, so CI is green. With a database (every local session), two assertions fail because they were written against the mock:

- `test_get_ok[/api/events/S01102?as_of=2026-09-30T00:00:00Z]`: S01102 was submitted at 2026-09-30 17:49 UTC, so it does not exist at midnight. Use `as_of=2026-09-30T23:59:59Z`.
- `test_time_travel_filters_incidents`: expects `[]` at 2026-07-01 and exactly 3 incidents at 2026-09-30. The real run has 6 specific incidents (1a x2, 2b x3, 3a x1) plus generic ones that open from April. Assert on the specific ones instead, for example: no incident with `cause_id in (1a, 2b, 3a)` at 2026-07-30, and all six present at 2026-09-30.

`test_get_ok[/api/incidents/INC-3a-mql-emea?...]` passes only because that id is the one the real engine also produces.
