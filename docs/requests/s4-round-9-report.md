# S4 round 9 report

| # | Item | Status |
|---|---|---|
| 1 | Date limit 2026-10-08 | Done. `SIM_END` in `web/lib/time.ts` and the fallback frontier day in `web/lib/hooks.tsx`. The time bar, slider, play loop, system page and Monitor chart follow it. |
| 2 | Outcome `excluded`, label "expected non-MQL" | Done. Outcome filter option, colored dot (muted) in the table and the row panel, and the State glyph. `bun run gen:api` produced no diff (types already on `dev`). |
| 3 | Several entities in one incident | Done. The incident panel has an Entity line under the title: one chip per entity, wrapping, no layout break. Titles already wrap. |

## Not verified

- No Interceptor capture this round. The seeded API here does not yet carry the round 9 engine (S2), so there is no `excluded` row or multi-entity incident to look at. `tsc` and lint are clean.
- The multi-entity key format is not in the contract. The chips split `entity_key` on `,` `;` `|`. If S2 joins with another separator, change the regex in `Entities` (`web/components/incident-detail.tsx`).
- The incidents table search still matches the whole `entity_key`, so it finds any entity of a group.
