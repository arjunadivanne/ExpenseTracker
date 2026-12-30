"""Next-month spending forecast retrieval and recomputation endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import (
    fetch_scope_transactions,
    recompute_anomalies_and_persist,
    recompute_and_store_forecast,
)
from app.services.forecaster import compute_forecast

router = APIRouter(prefix="/api/forecast", tags=["forecast"])


@router.get("")
async def get_forecast(
    household_id: Optional[str] = Query(default=None),
    exclude_anomalies: bool = Query(default=True),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        txs = fetch_scope_transactions(conn, auth.user_id, household_id or None)
    return compute_forecast(txs, exclude_anomalies=exclude_anomalies)


@router.post("/recompute")
async def recompute_forecast(
    household_id: Optional[str] = Query(default=None),
    exclude_anomalies: bool = Query(default=True),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    scope_hid = household_id or None
    with get_conn(settings) as conn:
        updated_anomalies = recompute_anomalies_and_persist(conn, auth.user_id, scope_hid)
        forecast = recompute_and_store_forecast(conn, auth.user_id, scope_hid, exclude_anomalies=exclude_anomalies)
        conn.commit()
    return {"updated_anomalies": updated_anomalies, "forecast": forecast}
