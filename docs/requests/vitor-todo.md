# Vitor's to-do list

In order. The director updates this file each round.

## Now

- [x] Neon passwords rotated and `~/.config/funnel-doctor/secrets.env` updated (values stay unquoted).
- [x] Vercel Authentication is off on both projects.
- [x] Interceptor is loaded in the Chrome profile "Interceptor Test", and Chrome is running with it open.
- [ ] Send S1, S3, S4 and S5 the same message: "Rebase on `dev`, then read your section of `docs/requests/director-replies.md` and do round 1." That message also covers S5's Vercel env rerun and S4's go-ahead.
- [ ] Open a new S2 session only when the director says S3 has merged.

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
