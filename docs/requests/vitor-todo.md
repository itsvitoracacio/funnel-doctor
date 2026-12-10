# Vitor's to-do list

In order. The director updates this file each round.

## Now

- [x] Neon passwords rotated; Vercel Authentication off; Interceptor connected.
- [ ] Tell me "merge to prod" once you read the dev to prod PR (I open it and wait for you).
- [ ] Open a new S2 session in `funnel-doctor-s2-detection` and send: "You are session S2, round 2, of Funnel Doctor. Create branch `feat/s2-wiring` from `origin/dev`, read `CLAUDE.md`, `docs/SPEC.md` and your section of `docs/requests/director-replies.md`, then do round 2."
- [ ] Send S3, S4 and S5 the same message: "Update from `dev`, then read your section of `docs/requests/director-replies.md` and do round 2." S5 waits by itself until prod has the merge.

## Triggers: who to tell what, and when

- [ ] S2's PR is open: tell S3 "S2's PR is up, do your round 2 review. The live run with real Slack and email is approved." (Approval stands unless I say otherwise.)
- [ ] S2's PR is merged and dev has deployed: tell S4 "S2 merged, do the re-test", and tell S5 "S2 merged, run the dev backfill". Tell me too, so I open the second `dev` to `prod` PR.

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
