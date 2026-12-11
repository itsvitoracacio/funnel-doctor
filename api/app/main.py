from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import alerts, events, health, incidents, opportunities, proposals, sim, watchlist, weekly

app = FastAPI(title="Funnel Doctor API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost(:\d+)?|.*\.vercel\.app)",
    allow_origins=[o.strip() for o in get_settings().web_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (
    health.router,
    sim.router,
    events.router,
    incidents.router,
    opportunities.router,
    alerts.router,
    weekly.router,
    proposals.router,
    watchlist.router,
):
    app.include_router(r)
