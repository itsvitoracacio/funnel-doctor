import json, sys, datetime as dt, collections, re
from m3 import *
import prop
from prop import best_start, base, jcall, UTC
GUIDE = {
 "Account (the company the lead belongs to). Every property here belongs to the account: a lead with no account has none of them, so they are all empty together and that is one fact, not many. has_account says whether the lead has one": ["has_account","fit_tier","customer_status","segment","region","account_country","employee_band","products_owned","account_owner","account_owner_name","ad_owner","cs_owner"],
 "Contact (the person)": ["lifecycle_stage","contact_country","seniority","function","title","is_free_email","email_domain"],
 "Where it came from": ["item_type","form_id","form_source","product_interest","campaign_id","campaign_type","campaign_channel","campaign_region","campaign_product","mql_source","priority"],
 "How it was assigned (incidental, use only if nothing above explains it)": ["owner_at_mql","assigned_to","assigned_ad_name","assigned_ad_region"],
}
prop.COLS[:] = [c for v in GUIDE.values() for c in v]
ORDER = {c: i for i, (k, v) in enumerate(GUIDE.items()) for c in v}
PROPOSE = """You help find out why sales is not working some inputs in a B2B funnel. The system worked for these inputs (no failed step), the sales window closed, and sales did not act. Something about them is being skipped, possibly deliberately and only from a certain date.

Columns you can use in a segment, grouped by the thing they describe. Some things depend on others: a property of an account cannot exist without the account, so the account is more structural than any of its properties.
{guide}

Plain code scanned single values and found these that are almost entirely unworked from some date on (each line gives the date plain code found, the count after it, and the unworked share before it):
{cands}

Propose segments worth testing. A segment is a SQLite WHERE clause over those columns: up to three conditions, several values of one column (IN), negation (<>, NOT IN, IS NULL). Do not use date columns; plain code finds the date.

What a good segment looks like: after its date it is 100% unworked and it is a rule a person could plausibly apply. Describe each fact once, at the most structural level that carries it: when several columns describe the same inputs because one underlies the others, give one segment on the underlying thing, not one per column. Do not ask questions.

Reply with one JSON object only: {{"segments":[{{"where":"...","why":"<one sentence>"}}]}}, at most 8 segments."""
REFINE = """This segment is not fully unworked from {start}: {nw} inputs inside it after that date were worked by sales.

Segment: {where}
Columns that tell those worked inputs apart from the unworked ones in the same segment (share among worked / share among unworked):
{diff}

Revise the segment so that, from its date on, it keeps the unworked inputs and drops the worked ones, with as few conditions as possible and without losing much size. If no column cleanly separates them, return the segment unchanged. Reply with one JSON object only: {{"where":"..."}}"""
RATE = """You rate candidate explanations for why sales is not working some inputs. Plain code measured each on real data: the date from which it is almost entirely unworked, the inputs after that date and their unworked share, the unworked share before it (low before and ~100% after means a real change), and overlap with other segments.

{items}

Rate each from 0 to 1 for being a real, deliberate pattern: large, pure, a visible change at the date, simple, and structural (about what the lead is, not an incidental field). Rate lower a segment that restates another one with different columns. Reply with one JSON object only: {{"ratings":[{{"id":0,"confidence":0.0,"reason":"<short>"}}]}}"""
def sel_ids(db, where, start=None):
    q = "SELECT COALESCE(submission_id, mql_id) FROM inputs WHERE " + (f"input_at >= '{start}' AND " if start else "outcome IN ('worked','unworked') AND step_failed IS NULL AND ") + f"({where})"
    return [x[0] for x in db.execute(q)]
def nconds(w): return 1 + len(re.findall(r"\bAND\b|\bOR\b", w, re.I))
def one(t):
    cols, rows = load(t); db = mkdb(cols, rows); key = {(r["submission_id"] or r["mql_id"]): r for r in rows}
    cands = prop.candidates(rows)
    guide = "\n".join(f"- {k}: {', '.join(v)}" for k, v in GUIDE.items())
    segs = [s["where"] for s in jcall(PROPOSE.format(guide=guide, cands="\n".join(cands) or "none")).get("segments", [])[:8] if "where" in s]
    tested = []
    def test(w, origin):
        try: ids = sel_ids(db, w)
        except Exception: return None
        m = best_start([key[i] for i in ids])
        if m: tested.append({"where": w, "metrics": m, "origin": origin})
        return m
    for w in segs: test(w, "proposed")
    for a in list(tested):  # refine impure segments
        m = a["metrics"]
        if m["share_after"] >= 1.0: continue
        after = [key[i] for i in sel_ids(db, a["where"], m["start"]) if i in key and key[i]["outcome"] in ("worked", "unworked") and key[i]["step_failed"] is None]
        wk = [r for r in after if r["outcome"] == "worked"]; un = [r for r in after if r["outcome"] == "unworked"]
        if not wk or not un: continue
        diff = []
        for c in prop.COLS:
            cw = collections.Counter(r[c] for r in wk); cu = collections.Counter(r[c] for r in un)
            for v, n in cw.items():
                pw, pu = n / len(wk), cu.get(v, 0) / len(un)
                if pw >= .5 and pu <= .2: diff.append((pw - pu, f"{c} = {v!r}: {pw:.0%} / {pu:.0%}"))
        diff.sort(reverse=True)
        if not diff: continue
        nw = jcall(REFINE.format(start=m["start"], nw=len(wk), where=a["where"], diff="\n".join(d for _, d in diff[:6]))).get("where")
        if nw and nw != a["where"]: test(nw, "refined")
    for a in tested: a["_sel"] = set(sel_ids(db, a["where"], a["metrics"]["start"]))
    tested.sort(key=lambda a: (-a["metrics"]["share_after"], nconds(a["where"]), -a["metrics"]["unworked_after"]))
    kept = []
    for a in tested:  # drop a segment that mostly restates one already kept
        if any(len(a["_sel"] & b["_sel"]) / max(1, min(len(a["_sel"]), len(b["_sel"]))) >= .85 for b in kept): continue
        kept.append(a)
    for i, a in enumerate(kept): a["id"] = i
    rated = jcall(RATE.format(items=json.dumps([{"id": a["id"], "where": a["where"], **a["metrics"]} for a in kept]))).get("ratings", []) if kept else []
    conf = {r["id"]: r.get("confidence", 0) for r in rated if "id" in r}
    for a in kept: a["confidence"] = conf.get(a["id"], 0)
    return {"tick": t.isoformat(), "tested": [{k: v for k, v in a.items() if k != "_sel"} for a in kept]}
if __name__ == "__main__":
    ticks = []; d = dt.datetime(2026, 5, 4, tzinfo=UTC)
    while d < dt.datetime(2026, 10, 8, tzinfo=UTC): ticks.append(d); d += dt.timedelta(days=7)
    ticks.append(dt.datetime(2026, 10, 8, tzinfo=UTC))
    if len(sys.argv) > 1: ticks = ticks[-int(sys.argv[1]):]
    with cf.ThreadPoolExecutor(4) as ex: res = list(ex.map(one, ticks))
    json.dump(res, open("p_results.json", "w"), indent=1, default=str)
    print("usage", USAGE, "cost_usd", round(USAGE["in"]*0.4e-6 + USAGE["out"]*1.6e-6, 3))
