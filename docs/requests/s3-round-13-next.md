# S3 round 13: what is left and what I would do next

1. Live grade. Run `AGENT_MODE=live APP_ENV=local uv run python scripts/oracle_eval.py` on an idle local database (it takes
   the table locks of the derived tables for the whole run, about 20 minutes). Cached model answers make a second run short.
2. Rewind. After #82 merges, merge `dev` into this branch, add `("watch_items", "first_seen_at")` and
   `("watch_seen", "seen_at")` to `RESET_AND_REWIND_EXTRA` in `api/app/sim/clock.py`, add `llm_cache` to
   `KNOWN_APP_TABLES` in `test_rewind.py`, call `watch.revert_after(conn, cutoff)` in `rewind`, and test a rewind with a
   dismissed and a promoted item.
3. Refine path unit test: the near-pure rule (`best_start(..., purity=0.8)`) starts at the earliest date that reaches 80%,
   which can include old worked inputs; start from the latest stretch instead.
4. Stub models: pick lines by structure so the stub finds 1a and 3a, then remove the xfail.
5. Questions in `s3-to-director-round-13.md`.
