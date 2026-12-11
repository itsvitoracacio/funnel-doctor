# Vitor's to-do list

In order. The director updates this file each round. Times are UTC-3; the presentation is about 02:20.

## Now

- [ ] Send S5: "Read your section of `docs/requests/director-replies.md` (round 6) and do it."
- [ ] Send S2: "Read your section of `docs/requests/director-replies.md` (round 6) and do it."
- [ ] Send S3: "Read your section of `docs/requests/director-replies.md` (round 6) and do it." (Reopen S3's session in `funnel-doctor-s3-agent` first.)
- [ ] Send S4: "Read your section of `docs/requests/director-replies.md` (rounds 5 and 6) and do it."
- [ ] Nothing deploys until the end. PR #19 (`dev` to `prod`) stays unmerged.

## Schedule

- 23:45 Tier 1 merged (SLA rule, `INC-001` ids, names, two verdict columns, navigator).
- 00:50 Tier 2 merged (the learning loop), or cut: `DETECTION_MODE=seeded` ships.
- 00:50 Upgrade both Vercel projects to Pro (the team's billing page, one month). Tell the director when it is done.
- 00:50 to 02:00 Single deploy, backfill of the Neon databases, checks, one rehearsal. The director asks you for a yes before `dev` goes to `prod`.

## Before the demo

- [ ] Set an OpenAI monthly spend limit.
- [ ] Confirm `ALERT_EMAIL_TO` is the address you signed up to Resend with. Without a verified domain, Resend sends only to that address.
- [ ] Run the live part on dev (SPEC 11.4) and confirm the Slack threads, the grouped P2 alert and the email arrive.

## After the demo

- [ ] Cancel Vercel Pro.
- [ ] Rotate the Slack, OpenAI, Resend and LangSmith keys.
- [ ] Remove or protect the public `/api/health/deep` URL if the project stays online.
