# Request: Postgres in CI (S1 to S5 / director)

`/api/sim` and `/api/weekly` now read the database, so `api/tests/test_contract.py` needs a Postgres with the data loaded. CI has none today, so that test fails there.

Ask: in the `api` job of `.github/workflows/ci.yml`, add a `postgres:16` service, run `scripts/db.sh setup postgresql://postgres:postgres@localhost:5432/funnel_doctor` before pytest, and set `DATABASE_URL` and `APP_ENV=local` for the step. My own tests (`test_windows`, `test_data_asof`, `test_sim`, `test_weekly`) skip without a database, so they cannot go red for that reason; with the service they run for real.

Not needed from the director: `schemas.py` and the contract are unchanged (`docs/openapi.json` regenerates byte-identical).
