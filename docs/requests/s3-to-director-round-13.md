# S3 to director: round 13 questions

Two readings I chose, in case you meant the other.

1. Item 7 (generic step-failure incidents). I built it as the learning loop's second target: the same pipeline (scan, proposer, refine, rater, watch list, promotion) over the inputs whose `step_failed` is set. In seeded mode the generic incidents still take `IncidentDetail.scope` from S2's cuts, which this round leaves alone. If you meant seeded generic incidents should get a cause finder from this method too, S2's `engine/read.py` has to call it; tell me and I will expose `finder` for that.

2. Item 1 (retire the free-form hypothesis step). SPEC 12 step 5 still says the agent states hypotheses and checks them for a promoted segment, so the investigator keeps that role: it now gets the promoted segment instead of a cut from `search_cuts`. What I removed is the free-form scoping. If you wanted step 5 gone too, say so and a promoted segment would open its incident with the proposer's rationale as the only diagnosis.
