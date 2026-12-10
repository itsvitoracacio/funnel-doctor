# S2 request: give CI a Postgres so the detection tests run

From S2 (detection) to the director, for S5 (`.github/`).

The detection tests (`tests/test_pipeline.py`, `test_detection.py`, `test_engine_isolated.py`) skip when no database is reachable, so today CI runs 16 tests and skips 28. To run them in CI:

1. Add a `postgres:16` service to the `api` job and export `DATABASE_URL` to it.
2. Before pytest, run `scripts/db.sh setup <url>` (it loads `packet/`, migrates and loads the `rc.*` oracle views).

The suite takes about 13 seconds against the full dataset.
