"""Smart Expense Tracker FastAPI entrypoint (direct DATABASE_URL mode)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import init_db
from app.routers import alerts, analytics, auth, budgets, forecast, households, rules, statements, transactions

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.db_configured:
        try:
            init_db(settings)
            logger.info("Database schema initialized and seeded.")
        except Exception as exc:
            logger.warning("Could not auto-initialize database on startup: %s", exc)
    yield


app = FastAPI(
    title="Smart Expense Tracker API",
    version="1.0.0",
    description="UPI & bank statement parser, categorizer, anomaly detector, and spending forecaster.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(statements.router)
app.include_router(transactions.router)
app.include_router(alerts.router)
app.include_router(analytics.router)
app.include_router(forecast.router)
app.include_router(budgets.router)
app.include_router(households.router)
app.include_router(rules.router)


@app.get("/api/health", tags=["system"])
async def health_check() -> dict:
    return {
        "status": "ok",
        "database_configured": settings.db_configured,
        "ai_fallback_enabled": settings.ai_enabled,
    }
