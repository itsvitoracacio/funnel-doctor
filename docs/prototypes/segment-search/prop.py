import json, sys, datetime as dt, collections
from m3 import *
import truth as TR
UTC = dt.timezone.utc
PUR = 1.0
MINN = 5
GUIDE = {
 "Who and what came in (a sales rep can see these and may decide on them)": ["item_type","form_id","form_source","product_interest","campaign_id","campaign_type","campaign_channel","campaign_region","campaign_product","priority","mql_source","fit_tier","customer_status","segment","region","account_country","contact_country","employee_band","seniority","function","title","lifecycle_stage","is_free_email","email_domain","products_owned"],
 "Who owns it (a rep can see these)": ["owner_at_mql","account_owner","account_owner_name","ad_owner","cs_owner","assigned_to","assigned_ad_name","assigned_ad_region"],
}
COLS = [c for v in GUIDE.values() for c in v]
def base(rows): return [r for r in rows if r["outcome"] in ("worked","unworked") and r["step_failed"] is None]
def best_start(sel):
    """sel: rows of one segment sorted by input_at. Earliest date from which the unworked share stays >= 95% (needs 10+ inputs)."""
    sel = sorted(sel, key=lambda r: r["input_at"]); n = u = 0; best = None
    for i in range(len(sel) - 1, -1, -1):
        n += 1; u += sel[i]["outcome"] == "unworked"
        if n >= MINN and u / n >= PUR: best = (i, n, u)
    if not best: return None
    i, n, u = best; before = sel[:i]
    return {"start": sel[i]["input_at"][:10], "n_after": n, "unworked_after": u, "share_after": round(u/n, 2), "n_before": len(before),
            "share_before": round(sum(r["outcome"]=="unworked" for r in before)/len(before), 2) if before else None}
def candidates(rows, k=40):
    b = base(rows); out = []
    for c in COLS:
        g = collections.defaultdict(list)
        for r in b: g[r[c]].append(r)
        if len(g) > 60: continue
        for v, xs in g.items():
            m = best_start(xs)
            if m: out.append((c, v, m))
    out.sort(key=lambda x: -x[2]["unworked_after"])
    return [f"{c} = {v!r}: from {m['start']}, {m['n_after']} inputs ({m['share_after']:.0%} unworked); before that {m['n_before']} inputs ({'n/a' if m['share_before'] is None else format(m['share_before'],'.0%')} unworked)" for c, v, m in out[:k]]
PROPOSE = """You help find out why sales is not working some inputs in a B2B funnel. The system worked for these inputs (no failed step), the sales window closed, and sales did not act. Something about them is being skipped, possibly deliberately and only from a certain date.

Columns you can use in a segment, in two groups:
{guide}

Plain code scanned single values and found these that are entirely unworked from some date on (each line gives the date plain code found, the count after it, and the unworked share before it):
{cands}

Propose segments worth testing. A segment is a SQLite WHERE clause over those columns: it can combine up to three conditions, list several values of one column (IN), and negate (<>, NOT IN, IS NULL). Look for combinations that explain the scan together, and for a rule a person would plausibly apply (for example by lead quality, priority, or origin). Do not use date columns; plain code finds the date. Do not ask questions.

Reply with one JSON object only: {{"segments":[{{"where":"...","why":"<one sentence>"}}]}}, at most 8 segments."""
RATE = """You rate candidate explanations for why sales is not working some inputs. For each segment, plain code measured it on real data: the date from which it is almost entirely unworked, how many inputs sit after that date, the unworked share before it (a low share before and 100% after means a real change), and how much of the segment is already explained by earlier segments in this list.

{items}

For each segment give a confidence from 0 to 1 that it is a real, deliberate pattern (large, clean, a visible change at the date, simple, not just a side effect of another segment) and not coincidence. Reply with one JSON object only: {{"ratings":[{{"id":0,"confidence":0.0,"reason":"<short>"}}]}}"""
def jcall(prompt):
    r = client.chat.completions.create(model=MODEL, temperature=0, messages=[{"role":"user","content":prompt}], timeout=60)
    with LOCK: USAGE["in"] += r.usage.prompt_tokens; USAGE["out"] += r.usage.completion_tokens; USAGE["calls"] += 1
    import re; m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
    try: return json.loads(m.group(0))
    except Exception: return {}
def one(t):
    cols, rows = load(t); db = mkdb(cols, rows)
    cands = candidates(rows)
    guide = "\n".join(f"- {k}: {', '.join(v)}" for k, v in GUIDE.items())
    segs = jcall(PROPOSE.format(guide=guide, cands="\n".join(cands) or "none")).get("segments", [])[:8]
    tested = []
    for i, s in enumerate(segs):
        try:
            ids = [x[0] for x in db.execute(f"SELECT COALESCE(submission_id, mql_id) FROM inputs WHERE outcome IN ('worked','unworked') AND step_failed IS NULL AND ({s['where']})")]
        except Exception: continue
        key = {(r["submission_id"] or r["mql_id"]): r for r in rows}
        m = best_start([key[i2] for i2 in ids])
        if m: tested.append({"id": len(tested), "where": s["where"], "metrics": m})
    for a in tested:  # overlap with earlier segments
        sa = set(x[0] for x in db.execute(f"SELECT COALESCE(submission_id, mql_id) FROM inputs WHERE input_at >= '{a['metrics']['start']}' AND ({a['where']})"))
        a["_sel"] = sa
    for j, a in enumerate(tested):
        a["metrics"]["share_already_in_earlier"] = round(len(a["_sel"] & set().union(*[b["_sel"] for b in tested[:j]])) / max(1, len(a["_sel"])), 2) if j else 0.0
    rated = jcall(RATE.format(items=json.dumps([{"id": a["id"], "where": a["where"], **a["metrics"]} for a in tested]))).get("ratings", []) if tested else []
    conf = {r["id"]: r.get("confidence", 0) for r in rated if "id" in r}
    for a in tested: a["confidence"] = conf.get(a["id"], 0)
    return {"tick": t.isoformat(), "cands": cands[:10], "tested": [{k: v for k, v in a.items() if k != "_sel"} for a in tested], "_rows": None}
if __name__ == "__main__":
    ticks = []; d = dt.datetime(2026, 5, 4, tzinfo=UTC)
    while d < dt.datetime(2026, 10, 8, tzinfo=UTC): ticks.append(d); d += dt.timedelta(days=7)
    ticks.append(dt.datetime(2026, 10, 8, tzinfo=UTC))
    if len(sys.argv) > 1: ticks = ticks[-int(sys.argv[1]):]
    with cf.ThreadPoolExecutor(4) as ex: res = list(ex.map(one, ticks))
    json.dump(res, open("p_results.json", "w"), indent=1, default=str)
    print("usage", USAGE, "cost_usd", round(USAGE["in"]*0.4e-6 + USAGE["out"]*1.6e-6, 3))
