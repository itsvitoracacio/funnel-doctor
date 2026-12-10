# S3 to director: one decision, and Vitor's later to-dos

## Decision needed

`api/app/routers/alerts.py` returns the scaffold mock row when `DATABASE_URL` is empty. CI has no database and `tests/test_contract.py` calls `/api/alerts`, so a database read would fail there. Keep this fallback, or change the test so the endpoint is skipped or mocked and the fallback can go.

## Things S3 found that other sessions own

- S2 must commit after each `dispatch`. See `docs/requests/s3-to-s2-integration.md`. Without it, a rolled-back tick loses delivery rows after the messages went out.
- `POST /api/sim/reset` empties `diagnoses`, so a reset also drops the diagnosis cache. See the same file.
- The model sometimes quotes a count it saw in a tool result, although the prompt says not to. The cache hash ignores counts, so a cached diagnosis can show an old number. The alert's own counts, value and SLA are always computed in code.
- The 1a diagnosis names both v2 forms, the CMS migration and the backfill. It does not say the MQL rule still matches the v1 IDs, because that rule is not in the data.

## What S3 did not verify

- The full tick path (engine, agent and delivery together). S2 has not wired it yet.
- Anything on Neon `dev` or `prod`. S3 ran only against a local database.
- `AGENT_MODE=cache_only` against a real table.

## Vitor's later to-dos (after the build sessions end)

1. Review PR #1 (S3) and merge it into `dev`.
2. After the `dev` deploy, call `POST /api/health/deep` once and confirm Slack, OpenAI and LangSmith report ok.
3. On `dev`, backfill with `deliver=false`, then advance live over the week of 2026-08-17. Check the demo criteria:
   - Slack shows the alerts in a thread.
   - The email arrives.
   - LangSmith project `funnel-doctor-dev` shows a trace per incident.
4. Resend without a verified domain sends only from `onboarding@resend.dev` and only to the address that signed up. Confirm `ALERT_EMAIL_TO` on both environments is that address.
5. Check the OpenAI monthly limit is set. Each diagnosis is two model calls.
6. Rehearse once more right before the presentation. A reset empties the diagnosis cache, and a live diagnosis takes about 5 to 8 seconds, with a 10 second cutoff before the template takes over.
7. When `dev` is good, open the `dev` to `prod` PR and merge it yourself.
