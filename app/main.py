from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.db.base import engine
from app.core.settings import get_settings
from app.api import auth, dashboard, satellites, ingestion, providers, alerts, health, admin, orbital, lab

logger = logging.getLogger("ssa_sentinel")
logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="SSA Sentinel",
    description="Orbital-data record investigation with OMM/TLE validation and station pass/Doppler prediction. "
                 "Risk scores are heuristic indicators, not attack probabilities "
                 "or laboratory measurement results.",
    version="1.0.0",
)

# CORS: restrict to the configured frontend origin(s) rather than "*"
# (spec section 46). Defaults to common local Vite dev ports.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    # Never leak raw internal errors to the frontend (spec section 77) --
    # HTTPExceptions we raise ourselves already carry safe messages; this
    # just ensures a consistent JSON envelope.
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred. It has been logged."},
    )


@app.on_event("startup")
def on_startup():
    """Check database connectivity; Alembic owns schema creation and upgrades."""
    try:
        with engine.connect():
            pass
        logger.info("Database connection verified.")
    except Exception:
        logger.exception("Database startup check failed")
        raise


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(satellites.router)
app.include_router(ingestion.router)
app.include_router(providers.router)
app.include_router(alerts.router)
app.include_router(admin.router)
app.include_router(orbital.router)
app.include_router(lab.router)
