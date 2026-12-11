"""OWNER: Session 5 (infra). `/api/health` is shallow and free. `/api/health/deep` checks every dependency and records a heartbeat."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import httpx
import psycopg
from fastapi import APIRouter, Response
from psycopg.types.json import Jsonb

from app.config import Settings, get_settings
from app.db import connection
from app.schemas import DeepHealth, Health, Heartbeat

router = APIRouter(prefix="/api/health", tags=["health"])

TIMEOUT_S = 4.0
OPENAI_URL = "https://api.openai.com/v1/models/{model}"
LANGSMITH_URL = "https://api.smith.langchain.com/api/v1/info"


@router.get("", response_model=Health)
def health() -> Health:
    s = get_settings()
    sha = os.getenv("VERCEL_GIT_COMMIT_SHA") or os.getenv("RENDER_GIT_COMMIT") or s.git_sha
    return Health(ok=True, env=s.app_env, version=sha[:7])


def _timed(fn) -> dict[str, Any]:
    """Run one check; never raises. Result: {ok, ms, ...detail}."""
    t0 = time.monotonic()
    try:
        out = fn()
    except Exception as e:  # a failed check is a result, not an error
        out = {"ok": False, "required": True, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    out["ms"] = round((time.monotonic() - t0) * 1000)
    return out


def _direct(s: Settings) -> psycopg.Connection:
    # Neon's pooler rejects the statement_timeout startup option, so it is set per transaction instead.
    return psycopg.connect(s.database_url, connect_timeout=4, options="-c timezone=UTC")


def _check_db(s: Settings) -> dict[str, Any]:
    if not s.database_url:
        return {"ok": False, "required": True, "error": "DATABASE_URL is not set"}
    # A direct connection with a short timeout: the shared pool would wait 30 s on a bad URL.
    with _direct(s) as conn, conn.transaction():
        conn.execute("SET LOCAL statement_timeout = 3000")
        row = conn.execute("SELECT count(*) FROM mql_events").fetchone()
    return {"ok": True, "required": True, "mql_events": row[0]}


def _check_slack(s: Settings) -> dict[str, Any]:
    required = s.delivery_mode == "live"
    if not s.slack_bot_token:
        return {
            "ok": not required,
            "required": required,
            "skipped": True,
            "error": "SLACK_BOT_TOKEN is not set",
        }
    r = httpx.post(
        "https://slack.com/api/auth.test",
        headers={"Authorization": f"Bearer {s.slack_bot_token}"},
        timeout=TIMEOUT_S,
    )
    body = r.json()
    if not body.get("ok"):
        return {"ok": False, "required": required, "error": body.get("error", f"http {r.status_code}")}
    return {"ok": True, "required": required, "team": body.get("team")}


def _check_openai(s: Settings) -> dict[str, Any]:
    required = s.agent_mode == "live"
    if not s.openai_api_key:
        return {
            "ok": not required,
            "required": required,
            "skipped": True,
            "error": "OPENAI_API_KEY is not set",
        }
    r = httpx.get(
        OPENAI_URL.format(model=s.openai_model),
        headers={"Authorization": f"Bearer {s.openai_api_key}"},
        timeout=TIMEOUT_S,
    )
    return {"ok": r.status_code == 200, "required": required, "status": r.status_code}


def _check_langsmith(s: Settings) -> dict[str, Any]:
    key = os.getenv("LANGSMITH_API_KEY", "")
    if not key:
        return {"ok": True, "required": False, "skipped": True, "error": "LANGSMITH_API_KEY is not set"}
    r = httpx.get(LANGSMITH_URL, headers={"x-api-key": key}, timeout=TIMEOUT_S)
    return {"ok": r.status_code == 200, "required": False, "status": r.status_code}


def _record(source: str, ok: bool, checks: dict[str, Any]) -> bool:
    """Write one heartbeats row. Returns False when the database cannot take it."""
    try:
        with _direct(get_settings()) as conn, conn.transaction():
            conn.execute("SET LOCAL statement_timeout = 3000")
            conn.execute(
                "INSERT INTO heartbeats (source, ok, checks) VALUES (%s, %s, %s)", (source, ok, Jsonb(checks))
            )
        return True
    except Exception:
        return False


@router.post("/deep", response_model=DeepHealth)
def deep(response: Response, source: str = "manual") -> DeepHealth:
    # Checks db, Slack auth.test, OpenAI and LangSmith in parallel (4 s timeout each).
    # (A comment, not a docstring: docstrings end up in docs/openapi.json, which S5 does not own.)
    # 503 when a required check fails. A check is required when the feature it serves is on:
    # the database always, Slack with DELIVERY_MODE=live, OpenAI with AGENT_MODE=live.
    s = get_settings()
    jobs = {"db": _check_db, "slack": _check_slack, "openai": _check_openai, "langsmith": _check_langsmith}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(_timed, lambda f=fn: f(s)) for name, fn in jobs.items()}
        checks = {name: fut.result() for name, fut in futures.items()}

    ok = all(c["ok"] or not c.get("required", True) for c in checks.values())
    checks["env"] = {
        "ok": True,
        "app_env": s.app_env,
        "agent_mode": s.agent_mode,
        "delivery_mode": s.delivery_mode,
    }
    if not _record(source, ok, checks):
        checks["heartbeat"] = {"ok": False, "required": False, "error": "could not write heartbeats row"}
    if not ok:
        response.status_code = 503
    return DeepHealth(ok=ok, checks=checks, recorded_at=datetime.now(UTC))


@router.get("/heartbeats", response_model=list[Heartbeat])
def heartbeats(limit: int = 50) -> list[Heartbeat]:
    limit = max(1, min(limit, 500))
    with connection() as conn:
        rows = conn.execute(
            "SELECT heartbeat_id, recorded_at, source, ok, checks FROM heartbeats ORDER BY heartbeat_id DESC LIMIT %s",
            (limit,),
        ).fetchall()
    return [Heartbeat(**r) for r in rows]
