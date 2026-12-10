# S2 request: stamp each daily tick at 23:59:59 UTC

From S2 (detection) to the director, for S1 (`POST /api/sim/advance`).

`run_tick(conn, as_of)` stamps incidents, events and SLA clocks with `as_of`. The detection dates in the brief only hold if the check of day D runs at the end of day D:

- 1a on `frm_demo_v2` needs 3 unmatched submissions; the third arrives 2026-08-07 17:53 UTC. A midnight tick opens it on 2026-08-08, so "1a exists at 2026-08-07" fails. A 23:59:59 tick opens it on 2026-08-07.
- 3a and 2b open on the tick after their first failure (2026-08-18 08:32 and 2026-09-01 16:08), so both dates in the brief hold either way.

So `advance` should call `run_tick` with `as_of = D 23:59:59 UTC` for each day D, and `sim_state.frontier` should land on such a moment. The engine itself works with any `as_of`; the tests use 23:59:59.
