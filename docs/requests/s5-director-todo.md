# S5 for the director: what stays open after this session

Owner of every item is Vitor unless it says S5. Tick items off in this file.

## Blocking S5's remaining checks

- [ ] Vercel, projects `funnel-doctor-api` and `funnel-doctor-web`, Settings, Deployment Protection: turn Vercel Authentication off for all deployments (recommended) or choose "Only Preview Deployments". S5's attempt was denied by the auto-mode check. Spec 11.8 needs the prod URL open without login.
- [ ] If previews stay protected: S5 creates a bypass secret and Vitor adds it as the GitHub Actions secret `VERCEL_AUTOMATION_BYPASS`. Not needed when protection is off everywhere.
- [ ] Merge PR #3 (`feat/s5-infra` into `dev`), then open and merge `dev` into `prod`. Neither deployed environment has `/api/health/deep` until then.

## After the merges (S5 session, tell it "continue")

- [ ] curl `/api/health` and `/api/health/deep` on dev and prod; `env` must differ.
- [ ] Test write to dev, row counts differ from prod, clean up.
- [ ] Break dev on purpose (invalid `DATABASE_URL` on Preview/`dev`), run the watchdog, confirm the email, restore.
- [ ] Screenshot of the prod web URL in a real browser (Interceptor).
- [ ] Record the measured cold start and the function timeout in `docs/ops.md`.

## After S2's engine is on dev

- [ ] Backfill dev: `POST $DEV_API_URL/api/sim/advance {"to": "2026-10-01T00:00:00Z", "deliver": false}` (command in `docs/ops.md`). Decide whether prod gets the same backfill before the demo.

## Watch for

- The watchdog schedule runs only from the default branch (`prod`), so it starts after the first `dev` to `prod` merge. Run it once by hand from the Actions tab, then check the first scheduled run.
- Dev runs `DELIVERY_MODE=live`, as S3 asked. A live advance on dev posts to the same Slack channel as prod. To make dev quiet again, set `delivery=dry_run` for dev in `scripts/vercel-env.sh`, run it, redeploy.
- Resend without a verified domain sends only to the address you signed up with, from `onboarding@resend.dev`. Watchdog and alert emails go only there.
- The Neon-Vercel integration had given Preview and Production the same prod `DATABASE_URL`. S5 scoped that variable to Production only. If the integration is ever reinstalled it may re-add itself to Preview; check `scripts/vercel-env.sh` output and the project's variables.
- `/api/health/deep` is public and calls Slack, OpenAI and LangSmith. Anyone with the URL can trigger it. Acceptable for a demo; remove the public URL or add a token if the project outlives it.
- Rotate the Slack, OpenAI, Resend and LangSmith keys after the demo.
