"""OWNER: Session 5 (infra). `/api/health` is shallow and free. `/api/health/deep` checks every dependency and records a heartbeat."""

import os
from datetime import UTC, datetime

from fastapi import APIRouter, Response

from app.config import get_settings
from app.schemas import DeepHealth, Health, Heartbeat

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("", response_model=Health)
def health() -> Health:
    s = get_settings()
    return Health(ok=True, env=s.app_env, version=os.getenv("VERCEL_GIT_COMMIT_SHA", s.git_sha)[:7])


@router.post("/deep", response_model=DeepHealth)
def deep(response: Response, source: str = "manual") -> DeepHealth:
    # Scaffold: no dependency is checked yet. Session 5 adds db, slack auth.test, openai, langsmith, and records a heartbeat.
    return DeepHealth(ok=True, checks={"scaffold": {"ok": True}}, recorded_at=datetime.now(UTC))


@router.get("/heartbeats", response_model=list[Heartbeat])
def heartbeats(limit: int = 50) -> list[Heartbeat]:
    return []
