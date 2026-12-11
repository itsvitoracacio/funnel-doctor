import os, sys, json, sqlite3, datetime as dt, decimal, re, threading, concurrent.futures as cf
import psycopg
from openai import OpenAI
sys.path.insert(0, "/private/tmp/claude-501/s/203903526317/scratchpad/exp")

def env(path, key):
    for l in open(os.path.expanduser(path)):
        if l.startswith(key + "="): return l.split("=", 1)[1].strip()
DB = env("/Users/vitor/Documents/Code/trm-take-home/api/.env", "DATABASE_URL")
client = OpenAI(api_key=env("~/.config/funnel-doctor/secrets.env", "OPENAI_API_KEY"))
SQL = open("/private/tmp/claude-501/s/203903526317/scratchpad/sql/big_table.sql").read().rstrip().rstrip(";")
MODEL = "gpt-4.1-mini"
USAGE = {"in": 0, "out": 0, "calls": 0}; LOCK = threading.Lock()

def load(tick):
    q = SQL.replace("TIMESTAMPTZ '2026-10-09 00:00:00+00'", f"TIMESTAMPTZ '{tick.isoformat()}'")
    with psycopg.connect(DB) as c, c.cursor() as cur:
        cur.execute("SET default_transaction_read_only = on"); cur.execute(q)
        cols = [d.name for d in cur.description]; rows = cur.fetchall()
    def cv(v):
        if isinstance(v, (dt.datetime, dt.date)): return v.isoformat()
        if isinstance(v, decimal.Decimal): return float(v)
        if isinstance(v, bool): return int(v)
        if isinstance(v, (list, tuple)): return ", ".join(map(str, v))
        return v
    rows = [dict(zip(cols, map(cv, r))) for r in rows]
    for r in rows:  # plain-code step checks: did a system step (1-4) fail for this input?
        why = []
        if r["outcome"] != "excluded":
            if r["mql_id"] is None: why.append("no_mql")
            else:
                if r["assigned_to"] == "SYS-QUEUE" or r["assigned_to"] is None: why.append("not_routed_to_ad")
                elif r["assigned_ad_gone_at_assignment"] or r["assigned_to_is_old_ad"]: why.append("routed_to_departed_ad")
                if r["alert_delivered"] in (0, None): why.append("alert_failed")
        r["step_failed"] = ",".join(why) or None
        r["has_account"] = int(r["account_id"] is not None)
    return cols + ["step_failed", "has_account"], rows

class SDB(sqlite3.Connection):
    cols = None
def mkdb(cols, rows):
    db = sqlite3.connect(":memory:", check_same_thread=False, factory=SDB); db.cols = cols
    db.execute(f"CREATE TABLE inputs ({','.join(chr(34)+c+chr(34) for c in cols)})")
    db.executemany(f"INSERT INTO inputs VALUES ({','.join('?'*len(cols))})", [[r[c] for c in cols] for r in rows])
    def auth(action, a, b, c, d):
        return sqlite3.SQLITE_OK if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION) else sqlite3.SQLITE_DENY
    db.set_authorizer(auth)
    return db

def run_sql(db, q, limit=25):
    import time
    t0 = time.time(); db.set_progress_handler(lambda: 1 if time.time() - t0 > 3 else 0, 10000)
    try:
        cur = db.execute(q); names = [d[0] for d in cur.description]; out = cur.fetchmany(limit)
        return json.dumps({"columns": names, "rows": out, "truncated_at": limit if len(out) == limit else None}, default=str)
    except Exception as e: return json.dumps({"error": str(e)[:200]})
    finally: db.set_progress_handler(None, 0)

TOOL = [{"type": "function", "function": {"name": "sql", "description": "Read-only SQLite SELECT over the table `inputs`. Returns at most 25 rows. Use aggregates (GROUP BY, COUNT, SUM, strftime) rather than listing rows.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}]

BRIEF_B = """You investigate why sales is not working some inputs in a B2B marketing funnel.

The table `inputs` has one row per input (form submission or list import) as of {as_of}. `outcome` is 'worked', 'unworked', 'within_window' (sales window still open) or 'excluded'. `step_failed` is non-null when a system step (MQL creation, routing, alert) failed for the input; those have a known engineering cause. Your target is inputs with outcome = 'unworked' AND step_failed IS NULL: the system worked, and sales did not. Date columns are ISO strings (use strftime for week or weekday).

Find segments of unworked inputs (a plain SQL WHERE condition over the table's columns) where something changed at a point in time: the segment was mostly worked before a date and is almost entirely unworked after it, or never worked at all. Prefer the simplest segment (few conditions, values listed when a column has several that behave the same). Check that your segment is not just a side effect of another column.

Finish with one JSON object and nothing else:
{{"findings":[{{"where":"<SQLite WHERE clause>","start_date":"YYYY-MM-DD","evidence":"<numbers: matching inputs, share unworked, share unworked before the start date>"}}]}}
Return an empty list if you find nothing solid. At most 5 findings."""

BRIEF_A = """A generic incident opened because many inputs failed the same system step without a known cause. The table `inputs` has one row per input as of {as_of}; `step_failed` is non-null where a system step failed. Focus group: {focus}.

Find what the failing inputs have in common that the passing inputs do not, using queries over the table. State the shared factor as a SQL WHERE clause and the date it began.

Finish with one JSON object and nothing else:
{{"findings":[{{"where":"<SQLite WHERE clause>","start_date":"YYYY-MM-DD","evidence":"<numbers>"}}]}}"""

def agent(brief, db, max_rounds=7):
    cols = db.cols
    brief += '\n\nColumns of `inputs`: ' + ', '.join(cols) + '. `input_at` is when the input arrived (the date to analyze over). Call the sql tool to explore; do not ask me questions.'
    msgs = [{"role": "user", "content": brief}]
    for rnd in range(max_rounds + 1):
        resp = client.chat.completions.create(model=MODEL, temperature=0, messages=msgs, tools=TOOL if rnd < max_rounds else None, timeout=60)
        with LOCK:
            USAGE["in"] += resp.usage.prompt_tokens; USAGE["out"] += resp.usage.completion_tokens; USAGE["calls"] += 1
        m = resp.choices[0].message
        msgs.append(m.model_dump(exclude_none=True))
        if not m.tool_calls:
            txt = m.content or ""
            j = re.search(r"\{.*\}", txt, re.S)
            try: return json.loads(j.group(0)), msgs
            except Exception: return {"findings": [], "parse_error": txt[:300]}, msgs
        for tc in m.tool_calls:
            try: q = json.loads(tc.function.arguments)["query"]
            except Exception: q = ""
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": run_sql(db, q)})
    return {"findings": []}, msgs
