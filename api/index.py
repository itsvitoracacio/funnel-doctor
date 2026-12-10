# Vercel entrypoint: exposes the FastAPI app. Local dev: `uv run uvicorn app.main:app --reload --port 8000`.
from app.main import app  # noqa: F401
