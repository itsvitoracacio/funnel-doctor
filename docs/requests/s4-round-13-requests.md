# S4 questions for the director, round 13

Three contract gaps. Until answered, the UI uses the guesses below and says so.

1. **`GET /api/opportunities` shape.** The contract says "per week the count ... with up to 5 sample inputs, and the total". I assumed `{ total, weeks: [{ week_start, count, samples: [{ item_id, ... }] }] }`, newest week first. Please confirm the field names, or send the real schema.
2. **Mode.** `GET /api/health` has no detection mode. The Watchlist tab's seeded-mode empty state ("the watchlist belongs to learning mode") currently shows whenever the list is empty, so a learning-mode run with nothing yet shows the same text. Could `Health` (or `SimState`) carry `detection_mode`?
3. **Rewind `to` format.** `POST /api/sim/rewind {to}` is sent as the end of the day (`2026-09-28T23:59:59Z`), the same format as `advance`. SPEC 2 says "day `to`". Confirm either format is accepted.
