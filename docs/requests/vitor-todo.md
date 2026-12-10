# Vitor's to-do list

In order. The director updates this file each round.

## Now

- [x] Neon passwords rotated; Vercel Authentication off; Interceptor connected; first prod merge done; round 2 sessions done.
- [ ] Vercel stopped deploying ("rate limited, retry in 24 hours", Hobby plan). Open vercel.com, project `funnel-doctor-api`, Deployments, and note when the limit lifts. If your deadline is before that, tell me: the options are Vercel Pro (paid, lifts the limit) or presenting on the current deployments plus local backfills.
- [ ] Check your inbox for "[Funnel Doctor] dev is DOWN" and the Slack channel for 3 threads of 3 messages and 9 emails from S3's live run. Tell me what arrived.
- [ ] Send S5 and S4 "Read your section of `docs/requests/director-replies.md` (round 3b) and do it."
- [ ] PR #19 (`dev` to `prod`) waits for the deploy limit. Do not merge it before it lifts.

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
