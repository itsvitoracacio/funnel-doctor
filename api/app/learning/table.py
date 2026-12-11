"""The table of the segment method (SPEC 12 step 2): one row per input, cut off at `as_of`.

The attributes come from `big_table.sql` (submission, MQL, contact, account, owner, campaign, routing, alert,
activity, opportunities, first status change). The outcome and the response window come from the pipeline trace, so the
table and the incidents agree on what is worked, unworked, within window or excluded. `step_failed` is plain code over
the system steps: it names the step that failed, when one did. `has_account` says whether the lead has an account.
"""

from __future__ import annotations

import datetime as dt
import decimal
from pathlib import Path
from typing import Any

from app.pipeline.source import Snapshot
from app.pipeline.trace import health_outcome, trace_all

SQL = (Path(__file__).with_name("big_table.sql")).read_text()


def _cv(v: Any) -> Any:
    if isinstance(v, dt.datetime):
        return v.isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v))
    return v


def step_failed(r: dict) -> str | None:
    """Which system step failed for this input, or None: 'no_mql', 'not_routed_to_ad', 'routed_to_departed_ad',
    'alert_failed' (several are joined with a comma). Excluded inputs never failed a step."""
    if r["outcome"] == "excluded":
        return None
    why = []
    if r["mql_id"] is None:
        why.append("no_mql")
    else:
        if r["assigned_to"] == "SYS-QUEUE" or r["assigned_to"] is None:
            why.append("not_routed_to_ad")
        elif r["assigned_ad_gone_at_assignment"] or r["assigned_to_is_old_ad"]:
            why.append("routed_to_departed_ad")
        if r["alert_delivered"] in (0, None):
            why.append("alert_failed")
    return ",".join(why) or None


def load(conn, snapshot: Snapshot) -> list[dict]:
    """The rows at `snapshot.as_of`, oldest first. `item_id` matches the pipeline's item ids; `ts` is `input_at`."""
    traces = trace_all(snapshot)
    cur = conn.execute(SQL, {"as_of": snapshot.as_of})
    rows: list[dict] = []
    for raw in cur.fetchall():
        item_id = raw["submission_id"] or raw["mql_id"]
        t = traces.get(item_id)
        if t is None:
            continue
        r = {k: _cv(v) for k, v in raw.items()}
        r["item_id"] = item_id
        r["ts"] = raw["input_at"]
        r["outcome"] = health_outcome({s.step: s.status for s in t.steps})[1]
        r["has_account"] = int(raw["account_id"] is not None)
        r["step_failed"] = step_failed(r)
        rows.append(r)
    rows.sort(key=lambda r: (r["ts"], r["item_id"]))
    return rows
