# Vitor's to-do list

In order. The director updates this file each round.

## Now

- [x] Neon passwords rotated; Vercel Authentication off; Interceptor connected; first prod merge done.
- [ ] Send S4 "Read your section of `docs/requests/director-replies.md` (round 4, including the answers to your report) and do it." S5 is done until the report passes. S1, S2 and S3 close.
- [ ] Check Slack (3 threads of 3 messages) and your inbox (9 alert emails and the "dev is DOWN" watchdog email) from the earlier live runs. Tell me what arrived.
- [ ] When S4's acceptance report passes, tell me "approved". Only then create the Render and Netlify accounts (steps will be in S5's runbook). Vercel's limit may lift first; check `funnel-doctor-api` Deployments around 16:51 UTC on 2026-12-11.
- [ ] PR #19 (`dev` to `prod`) stays unmerged until a host is ready.

## Before the demo

- [ ] Know these three things. Dev runs live delivery into the same Slack channel as prod, so use `deliver=false` for backfills. The watchdog schedule starts only after the first `dev` to `prod` merge; run it once by hand from the Actions tab. Each diagnosis is two OpenAI calls, and after a reset a live diagnosis takes 5 to 8 seconds.

- [ ] Merge PRs into `dev` when the director says they are ready. The director merges them if you want; say so.
- [ ] Open the Incidents page in a browser and look at the generic incidents (17 open over the backfill). If they clutter the page, ask for a narrower generic rule.
- [ ] Run the live part on dev (SPEC 11.4) and confirm the Slack threads, the grouped P2 alert and the email arrive, and that LangSmith shows a trace per incident.
- [ ] Set an OpenAI monthly spend limit.
- [ ] Confirm `ALERT_EMAIL_TO` is the address you signed up to Resend with. Without a verified domain, Resend sends only to that address.
- [ ] Rehearse once more right before the presentation.

## After the demo

- [ ] Rotate the Slack, OpenAI, Resend and LangSmith keys.
- [ ] Remove or protect the public `/api/health/deep` URL if the project stays online.
