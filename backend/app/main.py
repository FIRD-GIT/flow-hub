import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import engine, initialize_schema
from app.routers import jobs, trading, health, agents, flow, portfolio, discovery, email_updates, clipping, analysis, flo_tasks, algobars
from app.tasks.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_schema()
    from app.data_seeding import initialize_data
    initialize_data()
    start_scheduler()
    yield
    stop_scheduler()
    engine.dispose()


app = FastAPI(
    title="FLOW Hub API",
    description="Full Life Ops Web - Multi-agent AI workforce platform",
    version="1.0.0",
    lifespan=lifespan,
)

_parsed_cors_origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]
_CORS_WILDCARD = _parsed_cors_origins == ["*"]

app.add_middleware(
    CORSMiddleware,
    # Wildcard origins cannot be combined with credentialed requests, so the
    # wildcard mode explicitly disables credentials; explicit origins keep them.
    allow_origins=_parsed_cors_origins,
    allow_credentials=not _CORS_WILDCARD,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(jobs.router, prefix="/api/jobs", tags=["jobs"])
app.include_router(trading.router, prefix="/api/trading", tags=["trading"])
app.include_router(algobars.router)
app.include_router(health.router, prefix="/api/health", tags=["health"])
app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
app.include_router(flow.router, prefix="/api/flow", tags=["flow"])
app.include_router(portfolio.router, prefix="/api/portfolio", tags=["portfolio"])
app.include_router(discovery.router, prefix="/api/discovery", tags=["discovery"])
app.include_router(email_updates.router, prefix="/api/email-updates", tags=["email-updates"])
app.include_router(clipping.router, prefix="/api/clipping", tags=["clipping"])
app.include_router(analysis.router, prefix="/api/clipping", tags=["clipping-analysis"])
app.include_router(flo_tasks.router, prefix="/api/flo", tags=["flo-tasks"])

# Tracker UI — served by the same FastAPI process (no separate backend).
# Static files live at backend/app/static/applications/.
_STATIC_DIR = Path(__file__).resolve().parent / "static" / "applications"
app.mount(
    "/applications",
    StaticFiles(directory=str(_STATIC_DIR), html=True),
    name="applications",
)


@app.get("/")
async def root():
    return {"message": "FLOW Hub API", "version": "1.0.0"}


@app.get("/healthz")
async def healthz():
    """Lightweight process health check for Docker/CI/proxies."""
    return {"status": "ok", "service": "flow-hub-backend", "version": "1.0.0"}


@app.get("/api")
async def api_root():
    return {
        "message": "FLOW Hub API",
        "endpoints": {
            "jobs": "/api/jobs",
            "trading": "/api/trading",
            "algobars_webhook": "/api/trading/algobars-webhook",
            "health": "/api/health",
            "agents": "/api/agents",
            "flow": "/api/flow",
            "portfolio": "/api/portfolio",
            "discovery": "/api/discovery",
            "email_updates": "/api/email-updates",
            "clipping": "/api/clipping",
            "flo_tasks": "/api/flo/tasks",
        },
    }