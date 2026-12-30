"""Unusual payments alerts queue and uncategorized review queue."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import ensure_household_access, fetch_scope_transactions, recompute_and_store_forecast

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
async def get_alerts(
    household_id: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        rows = fetch_scope_transactions(conn, auth.user_id, household_id or None)
    anomalies = [r for r in rows if r.get("is_anomaly") and not r.get("user_dismissed_anomaly")]
    anomalies.sort(key=lambda r: (-float(r.get("anomaly_score") or 0), str(r.get("tx_date") or "")))
    uncategorized = [r for r in rows if r.get("category_slug") == "uncategorized" and not r.get("is_internal_transfer")]
    return {
        "anomaly_count": len(anomalies),
        "uncategorized_count": len(uncategorized),
        "anomalies": anomalies,
        "uncategorized": uncategorized[:100],
    }


@router.post("/{tx_id}/dismiss")
async def dismiss_anomaly(
    tx_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id, user_id, household_id from public.transactions where id = %s", (tx_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Transaction not found.")
            scope_hid = str(row["household_id"]) if row.get("household_id") else None
            if scope_hid:
                ensure_household_access(conn, auth.user_id, scope_hid)
            elif str(row["user_id"]) != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")
            cur.execute("update public.transactions set user_dismissed_anomaly = true, updated_at = now() where id = %s", (tx_id,))
        recompute_and_store_forecast(conn, auth.user_id, scope_hid, exclude_anomalies=True)
        conn.commit()
    return {"dismissed": True, "id": tx_id}
