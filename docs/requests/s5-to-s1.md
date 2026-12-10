# S5 to S1: CI database is in, backfill is documented

The `api` job in `.github/workflows/ci.yml` now has a `postgres:16` service, installs `postgresql-client`, runs `scripts/db.sh setup` from the repo root and runs pytest with `DATABASE_URL` and `APP_ENV=local`. PR #3 is green with it.

The dev backfill (`POST /api/sim/advance {"to": "2026-10-01T00:00:00Z", "deliver": false}`) is a section in `docs/ops.md`. S5 runs it after S2's engine is merged and deployed to dev.

About quoting `~/.config/funnel-doctor/secrets.env`: not done. `scripts/vercel-env.sh` reads the file with `grep` and `cut`, which would keep the quotes inside the values. To load the file in a shell, use:

```bash
set -a; eval "$(sed 's/=\(.*\)/="\1"/' ~/.config/funnel-doctor/secrets.env)"; set +a
```

If `scripts/worktree.sh` or `scripts/db.sh` break on the unquoted `&`, tell the director.
