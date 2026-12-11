"""Replay the learning loop to 2026-10-09 and grade it against the known patterns (SPEC 12, "Grading").

    uv run python scripts/oracle_eval.py [--step-days 1] [--no-langsmith]

Uses AGENT_MODE from the environment or api/.env (stub = fixed-rule models, live = gpt-4.1-mini). Runs the real daily
tick in learning mode inside one transaction on the local database and rolls it back, so nothing stays in it; model
answers are cached in `llm_cache` and kept. The grade goes to LangSmith as an experiment on the dataset
`funnel-doctor-oracle-segments` (one example per pattern), unless `--no-langsmith` or no LangSmith key is set.
"""

import argparse
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DETECTION_MODE", "learning")
os.environ["DETECTION_MODE"] = "learning"

import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

from app.agent.oracle import Grade, grade, replay  # noqa: E402
from app.agent.tracing import _TraceSettings  # noqa: E402
from app.config import get_settings  # noqa: E402

START = datetime(2026, 4, 1, tzinfo=UTC)
END = datetime(2026, 10, 8, 23, 59, 59, tzinfo=UTC)
DATASET = "funnel-doctor-oracle-segments"
PATTERNS = ["newsletter", "tier", "customers", "cause 1a", "cause 2b", "cause 3a"]


def to_langsmith(g: Grade, mode: str, seconds: float) -> str | None:
    t = _TraceSettings()
    if not t.langsmith_api_key:
        print("no LangSmith key: skipping the experiment")
        return None
    from langsmith import Client, evaluate

    client = Client(api_key=t.langsmith_api_key, api_url=t.langsmith_endpoint)
    if not client.has_dataset(dataset_name=DATASET):
        ds = client.create_dataset(
            DATASET, description="One example per known pattern; graded by the replay."
        )
        client.create_examples(dataset_id=ds.id, inputs=[{"pattern": p} for p in PATTERNS])
    result = g.as_dict()

    def target(inputs: dict) -> dict:
        return result["patterns"][inputs["pattern"]]

    def found(outputs: dict) -> dict:
        return {"key": "on_watchlist", "score": 1.0 if outputs["on_watchlist"] else 0.0}

    def promoted(outputs: dict) -> dict:
        return {"key": "promoted", "score": 1.0 if outputs["promoted"] else 0.0}

    def date_error(outputs: dict) -> dict:
        d = outputs["date_error_days"]
        return {"key": "date_error_days", "score": float(d) if d is not None else -1.0}

    def extras(runs: list, examples: list) -> dict:
        return {"key": "extra_watch_items", "score": float(result["extra_watch_items"])}

    exp = evaluate(
        target,
        data=DATASET,
        evaluators=[found, promoted, date_error],
        summary_evaluators=[extras],
        experiment_prefix=f"oracle-{mode}",
        metadata={"agent_mode": mode, "watch_items": result["watch_items"], "replay_seconds": round(seconds)},
        client=client,
    )
    return getattr(exp, "experiment_name", None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step-days", type=int, default=1)
    ap.add_argument("--no-langsmith", action="store_true")
    a = ap.parse_args()

    s = get_settings()
    if s.app_env != "local":
        sys.exit("refusing to run outside APP_ENV=local")
    t0 = time.time()
    with psycopg.connect(s.database_url, row_factory=dict_row, options="-c timezone=UTC") as conn:
        replay(conn, START, END, step_days=a.step_days)
        g = grade(conn, END)
        rows = conn.execute(
            "SELECT id, target, status, first_seen_at::date AS seen, promoted_at::date AS prom, start_date, "
            "confidence, where_clause FROM watch_items ORDER BY id"
        ).fetchall()
        conn.rollback()
    seconds = time.time() - t0
    print(f"mode={s.agent_mode} watch_items={g.watch_items} replay={seconds:.0f}s")
    for r in rows:
        print(
            f"  {r['id']} {r['target']:5} {r['status']:9} seen {r['seen']} promoted {r['prom']} start {r['start_date']} "
            f"conf {r['confidence']:.2f}  {r['where_clause'][:90]}"
        )
    for p in g.patterns:
        if p.on_watchlist:
            print(
                f"  {p.name}: on the watchlist {p.on_watchlist}, promoted {p.promoted}, date error {p.date_error_days} days"
            )
        else:
            print(f"  {p.name}: NOT FOUND")
    print(f"  extra watch items (match nothing known): {len(g.extras)}")
    for e in g.extras:
        print(f"    {e['id']} {e['status']} {e['first_seen']} {e['where'][:90]}")
    if not a.no_langsmith:
        name = to_langsmith(g, s.agent_mode, seconds)
        if name:
            print(f"LangSmith experiment: {name} (dataset {DATASET})")


if __name__ == "__main__":
    main()
