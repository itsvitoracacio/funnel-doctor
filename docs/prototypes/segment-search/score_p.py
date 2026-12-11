import json, datetime as dt, sys
from m3 import *
import truth as TR
TH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
res = json.load(open("p_results.json"))
NEWS = dt.date(2026,6,30); TIER = dt.date(2026,7,1)
tg = {"newsletter": (TR.T["newsletter"], NEWS),
      "tier D/none, not P1 (from 01/07)": ({i for i, r in TR.unw.items() if TR.tier_slice(r) and r["ts"].date() >= TIER}, TIER),
      "customers": ({i for i, r in TR.unw.items() if r.get("customer_status") == "Customer"}, dt.date(2026,4,6))}
first = {}; extras = {}
for r in res:
    t = dt.datetime.fromisoformat(r["tick"]); cols, rows = load(t); db = mkdb(cols, rows)
    present = {(x["submission_id"] or x["mql_id"]) for x in rows}
    kept = []
    for a in r["tested"]:
        if a["confidence"] < TH: continue
        sel = {x[0] for x in db.execute(f"SELECT COALESCE(submission_id, mql_id) FROM inputs WHERE input_at >= '{a['metrics']['start']}' AND ({a['where']})")}
        kept.append((a, sel))
    for name, (T, ts) in tg.items():
        vis = T & present
        if len(vis) < 5: continue
        good = [(a, s) for a, s in kept if s and len(s & T) / len(s) >= .5]
        u = set().union(*[s for _, s in good]) if good else set()
        if good and len(u & vis) / len(vis) >= .8 and name not in first:
            ds = [abs((dt.date.fromisoformat(a["metrics"]["start"]) - ts).days) for a, _ in good]
            first[name] = (r["tick"][:10], "recall", round(len(u & vis) / len(vis), 2), "best date error days", min(ds), "|".join(a["where"][:70] for a, _ in good))
    for a, s in kept:
        if not any(s and len(s & T) / len(s) >= .5 for T, _ in tg.values()): extras[a["where"][:110]] = (r["tick"][:10], round(a["confidence"], 2))
print("threshold", TH)
for n in tg: print(n, "->", first.get(n, "NOT CAUGHT"))
print("kept findings matching nothing:", len(extras))
for k, v in list(extras.items())[:12]: print(" ", v, k)
