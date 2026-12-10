# Vitor's to-do list after S2

For the director to keep track of. Written by S2; Vitor is the only person who can do these.

## Do before closing the S2 session

- [ ] Rotate the Neon dev and prod database passwords. S2 printed them in its session output by mistake; they are not in git or any PR.
- [ ] Give the director session this file and `docs/requests/s2-to-sessions.md` (on branch `feat/s2-detection`, or `dev` once PR #2 is merged), and ask it to relay each section.
- [ ] Review PR #2 and merge it into `dev`.

## Later

- [ ] Merge PR #4 (S1), PR #1 (S3) and PR #3 (S5) into `dev`. They merge cleanly with PR #2 in any order.
- [ ] After the merges: run `scripts/db.sh setup` and the backfill (`POST /api/sim/advance` with `deliver:false`) on the Neon `dev` database, and check 1a=48, 2b=28, 3a=61 in the app.
- [ ] Open the Incidents page in a browser once S4 has wired it, and look at the generic incidents. 17 generic incidents open over the backfill (3 open at 2026-09-30). If they clutter the page, ask S2 to narrow the generic rule further.
- [ ] Before the live demo: run one real `advance` with `deliver:true` over the week of 2026-08-17 on a reset database and confirm the Slack thread and the email arrive. S2 has not tested a live send.
- [ ] Decide the double-send risk (director item 4 in `s2-to-sessions.md`) before that live run.
- [ ] Open a new S2 session if the director or S1 changes something that affects detection (tick time, spec changes, the generic rule).
