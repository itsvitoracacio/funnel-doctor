"""Replay the learning loop to 2026-10-01 and grade it against the three known causes (SPEC 12, "Grading").

    uv run python scripts/oracle_eval.py [--catalog real|test] [--step-days 1] [--no-langsmith]

Uses AGENT_MODE from the environment or api/.env (stub = deterministic matcher, live = the model). Reads the local
database only; nothing is written to it. The grade goes to LangSmith as an experiment on the dataset
`funnel-doctor-oracle` (one example per known cause), unless `--no-langsmith` or no LangSmith key is set.
"""

import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

from app.agent.oracle import Grade, grade, replay  # noqa: E402
from app.agent.tracing import _TraceSettings  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.constants import ORACLE_CAUSE_COUNTS  # noqa: E402
from app.pipeline.source import load_snapshot  # noqa: E402

START = datetime(2026, 4, 1, tzinfo=UTC)
END = datetime(2026, 10, 1, tzinfo=UTC)
DATASET = "funnel-doctor-oracle"


def to_langsmith(g: Grade, mode: str, catalog: str, seconds: float) -> str | None:
    t = _TraceSettings()
    if not t.langsmith_api_key:
        print("no LangSmith key: skipping the experiment")
        return None
    from langsmith import Client, evaluate

    client = Client(api_key=t.langsmith_api_key, api_url=t.langsmith_endpoint)
    if not client.has_dataset(dataset_name=DATASET):
        ds = client.create_dataset(
            DATASET, description="One example per known root cause; graded by the replay."
        )
        client.create_examples(
            dataset_id=ds.id,
            inputs=[{"cause_id": c} for c in ORACLE_CAUSE_COUNTS],
            outputs=[{"items": n} for n in ORACLE_CAUSE_COUNTS.values()],
        )
    result = g.as_dict()

    def target(inputs: dict) -> dict:
        return result["causes"][inputs["cause_id"]]

    def found(outputs: dict) -> dict:
        return {"key": "found", "score": 1.0 if outputs["found"] else 0.0}

    def recall(outputs: dict) -> dict:
        return {"key": "recall", "score": outputs["recall"]}

    def precision(outputs: dict) -> dict:
        return {"key": "precision", "score": outputs["precision"]}

    def lag(outputs: dict) -> dict:
        d = outputs["days_after_first_bad_item"]
        return {"key": "days_after_first_bad_item", "score": float(d) if d is not None else -1.0}

    def wrong(runs: list, examples: list) -> dict:
        return {"key": "wrong_proposals", "score": float(result["wrong_proposals"])}

    exp = evaluate(
        target,
        data=DATASET,
        evaluators=[found, recall, precision, lag],
        summary_evaluators=[wrong],
        experiment_prefix=f"oracle-{mode}-{catalog}",
        metadata={
            "agent_mode": mode,
            "catalog": catalog,
            "proposals": result["proposals"],
            "replay_seconds": round(seconds),
        },
        client=client,
    )
    return getattr(exp, "experiment_name", None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", choices=["real", "test"], default="real")
    ap.add_argument("--step-days", type=int, default=1)
    ap.add_argument("--no-langsmith", action="store_true")
    a = ap.parse_args()

    if a.catalog == "test":
        from tests.learning_support import GENERIC_CATALOG as catalog
    else:
        from app.learning import catalog

    s = get_settings()
    if s.app_env != "local":
        sys.exit("refusing to run outside APP_ENV=local")
    t0 = time.time()
    with psycopg.connect(s.database_url, row_factory=dict_row, options="-c timezone=UTC") as conn:
        records = replay(conn, START, END, catalog=catalog, step_days=a.step_days)
        g = grade(records, load_snapshot(conn, END))
    seconds = time.time() - t0
    print(f"mode={s.agent_mode} catalog={a.catalog} proposals={len(records)} replay={seconds:.0f}s")
    for r in records:
        p = r.proposal
        what = (
            f"{p.check.template} caught={p.backtest.caught} fp={p.backtest.false_positives}"
            if p.check
            else "no check"
        )
        scope = " & ".join(f"{c.dimension}={c.value}" for c in p.scope.conditions) if p.scope else "-"
        print(
            f"  {r.proposed_at:%Y-%m-%d} {'scoped' if p.scoped else 'UNSCOPED'} [{scope}] {what} {p.trace_url or ''}"
        )
    for c in g.causes:
        lag = f"{c.days_after_first_bad} days after the first bad item" if c.found else "not found"
        print(
            f"  {c.cause_id}: {'FOUND' if c.found else 'MISSED'} recall={c.recall:.2f} precision={c.precision:.2f} {c.template or ''} ({lag})"
        )
    print(f"  wrong proposals (unscored): {len(g.wrong)}")
    if not a.no_langsmith:
        name = to_langsmith(g, s.agent_mode, a.catalog, seconds)
        if name:
            print(f"LangSmith experiment: {name} (dataset {DATASET})")


if __name__ == "__main__":
    main()
