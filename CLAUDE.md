# Funnel Doctor: rules for every session

Read `docs/SPEC.md` first, then your brief in `docs/sessions/`. The spec is the source of truth; the brief says what you own.

## How we work

- **One owner per file** (SPEC section 10). Edit only what your brief says you own. Need something elsewhere (a schema field, a constant, an interface change)? Write `docs/requests/<session>-<topic>.md`, commit it, and tell Vitor to relay it to the director session. Do not work around it.
- **Contract first.** `api/app/schemas.py` is the HTTP contract and is not yours to edit. If your router needs a field that is missing, make a request. Mocks in `api/app/mock.py` keep every endpoint answering until its owner replaces it.
- **Git.** Work in your own worktree on your own `feat/<slug>` branch (`scripts/worktree.sh <slug>` creates both). Conventional Commits (`feat(api): ...`, `fix(web): ...`), small commits, a body that says why. Rebase on `dev` often. Never push to `dev` or `prod`; push your feature branch and open a PR into `dev` when the brief's definition of done is met. No force-push.
- **Verification is part of the work.** Run the checks named in your brief and show the output in the PR description. Web output is verified in a real browser (Interceptor skill), not with curl. Say what you could not verify.
- **Time is short.** The whole system ships today. Prefer the simplest thing that meets the spec; do not build what the brief does not list.

## Stack and commands

- API: Python 3.12, FastAPI, psycopg 3, LangGraph/LangChain (OpenAI), LangSmith. Use `uv`, never pip. From `api/`: `uv sync`, `uv run pytest -q`, `uv run ruff check . && uv run ruff format .`, `uv run uvicorn app.main:app --reload --port 8000`.
- Web: Next.js (App Router), TypeScript, Tailwind, shadcn/ui. Use `bun`, never npm. From `web/`: `bun install`, `bun run dev`, `bun run lint`, `bun run build`, `bun run gen:api`.
- Contract: after any change to `schemas.py`, run `scripts/export_openapi.sh` and `bun run gen:api` and commit both outputs (CI checks them). Only the director changes `schemas.py`.
- Database: `scripts/db.sh setup postgresql://localhost/<db>` loads the data and migrations into any Postgres. Your worktree script already created a local database for you and wrote `api/.env`.
- Secrets live in `~/.config/funnel-doctor/secrets.env`, never in the repo. Never print or commit a key.
- Always set timezone to UTC in queries; `psql` shows local time by default.

## Data facts that bite

- Window 2026-04-01 to 2026-09-30, UTC. 1,107 MQLs, 1,110 form submissions. Oracle cause counts: 1a=48, 2b=28, 3a=61 (`rc.flag_long`, loaded in dev databases by `scripts/db.sh oracle`).
- Columns that describe *today*, not the past, are listed in `api/app/asof.py`. Never use them for an `as_of` view.
