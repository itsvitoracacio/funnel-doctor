# Vitor's to-do list

In order. The director updates this file each round.

## Now

- [ ] Neon console: rotate the passwords of `funnel-doctor-dev` and `funnel-doctor-prod`. Put the new connection strings in `~/.config/funnel-doctor/secrets.env` (do not quote the values). Then tell S5 to rerun `scripts/vercel-env.sh`.
- [ ] Vercel, both projects, Settings, Deployment Protection: turn Vercel Authentication off for all deployments. This lets the panel open the dev and prod URLs without a login.
- [ ] Interceptor for S4: follow `s4-interceptor-setup.md` (load the extension in one Chrome profile, set Context ID `interceptor-test`), tell S4 the profile, then say "continue". Approve S4's push and PR into `dev`.
- [ ] Send each session the same message: "Rebase on `dev`, then read your section of `docs/requests/director-replies.md` and do round 1."
- [ ] Open a new S2 session only when the director says S3 has merged.

## Before the demo

- [ ] Merge PRs into `dev` when the director says they are ready. The director merges them if you want; say so.
- [ ] Open the Incidents page in a browser and look at the generic incidents (17 open over the backfill). If they clutter the page, ask for a narrower generic rule.
- [ ] Run the live part on dev (SPEC 11.4) and confirm the Slack threads, the grouped P2 alert and the email arrive, and that LangSmith shows a trace per incident.
- [ ] Check the OpenAI monthly limit. Each diagnosis is two model calls.
- [ ] Confirm `ALERT_EMAIL_TO` is the address you signed up to Resend with. Without a verified domain, Resend sends only to that address.
- [ ] Rehearse once more right before the presentation.

## After the demo

- [ ] Rotate the Slack, OpenAI, Resend and LangSmith keys.
- [ ] Remove or protect the public `/api/health/deep` URL if the project stays online.
