# S4 round 3 report: SPEC 11 re-test on a local backfill

Local database backfilled to 2026-10-01 with `deliver=false` on `dev` at PR #16/#18. Pages opened in real Chrome (Interceptor Test profile), production build of `web/`.

## Results

| SPEC 11 | Result |
|---|---|
| 1. Incidents page at 2026-09-30 | ✓ 6 open: 1a frm_demo_v2 28, 1a frm_contact_v2 20, 3a 61, 2b 8 + 10 + 10. Oracle: 1a 48, 2b 28, 3a 61. |
| 2. Time travel | ✓ 08-05: none open. 08-10: 1a (frm_demo_v2). 08-19: 1a x2 and 3a. 09-02: plus 2b x2 (AD-NA-02 opens 09-03). |
| 3. Input detail | ✓ S01105 (3a): six steps, the failed step shows reason, and each step expands its lookups (name, table, filter, result). |
| 6. Weekly | ✓ reported, recomputed and corrected series; verification "0 diffs in 54 checks"; 2026-08-17 corrected 38 / 4 vs recomputed 28 / 3; bars drill down to MQL rows. |

## Change made because of the test

The Incidents page listed the two resolved generic incidents from 2026-05-19 at every date, so "shows none" at 08-05 was false on screen. It now shows open and acknowledged incidents by default, with "show N resolved" to see history. The Monitor strip already hid resolved ones.

## Not covered

- Screenshots on the deployed dev URL: wait for the second `dev` to `prod` PR to deploy.
- Play, advance, acknowledge and resolve were not exercised (they write).
- `bun run dev` blank page on a hard load of `/` is still undiagnosed (production build is fine).
