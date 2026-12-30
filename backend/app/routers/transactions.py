"""Transactions listing, inline editing, rule learning, scope move, and CSV export."""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import (
    ensure_household_access,
    fetch_scope_transactions,
    load_category_maps,
    recompute_anomalies_and_persist,
    recompute_and_store_forecast,
    serialize_row,
)

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


class TransactionUpdateRequest(BaseModel):
    category_id: Optional[str] = None
    merchant_normalized: Optional[str] = None
    notes: Optional[str] = None
    is_internal_transfer: Optional[bool] = None
    user_dismissed_anomaly: Optional[bool] = None
    save_rule: bool = False
    rule_pattern: Optional[str] = None
    move_to_household_id: Optional[str] = None
    move_to_personal: bool = False


def _filter_rows(
    rows: List[Dict[str, Any]],
    search: Optional[str],
    category_id: Optional[str],
    direction: Optional[str],
    date_from: Optional[str],
    date_to: Optional[str],
    anomalies_only: bool,
    uncategorized_only: bool,
) -> List[Dict[str, Any]]:
    out = rows
    if search:
        s = search.strip().lower()
        out = [
            r for r in out
            if s in (r.get("merchant_normalized") or "").lower()
            or s in (r.get("description_raw") or "").lower()
            or s in (r.get("upi_handle") or "").lower()
            or s in (r.get("notes") or "").lower()
        ]
    if category_id:
        out = [r for r in out if r.get("category_id") == category_id]
    if direction in ("debit", "credit"):
        out = [r for r in out if r.get("direction") == direction]
    if date_from:
        out = [r for r in out if str(r.get("tx_date") or "")[:10] >= date_from]
    if date_to:
        out = [r for r in out if str(r.get("tx_date") or "")[:10] <= date_to]
    if anomalies_only:
        out = [r for r in out if r.get("is_anomaly") and not r.get("user_dismissed_anomaly")]
    if uncategorized_only:
        out = [r for r in out if r.get("category_slug") == "uncategorized"]
    return out


@router.get("")
async def list_transactions(
    household_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    category_id: Optional[str] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    anomalies_only: bool = Query(default=False),
    uncategorized_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        rows = fetch_scope_transactions(conn, auth.user_id, household_id or None)
    filtered = _filter_rows(
        rows, search, category_id, direction, date_from, date_to, anomalies_only, uncategorized_only
    )
    return {
        "total": len(filtered),
        "offset": offset,
        "limit": limit,
        "items": filtered[offset : offset + limit],
    }


@router.patch("/{tx_id}")
async def update_transaction(
    tx_id: str,
    payload: TransactionUpdateRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select * from public.transactions where id = %s", (tx_id,))
            existing_raw = cur.fetchone()
            if not existing_raw:
                raise HTTPException(status_code=404, detail="Transaction not found.")
            existing = serialize_row(existing_raw)
            scope_hid = existing.get("household_id")
            if scope_hid:
                ensure_household_access(conn, auth.user_id, scope_hid)
            elif existing.get("user_id") != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")

            sets: List[str] = []
            vals: List[Any] = []
            if payload.category_id is not None:
                sets.extend(["category_id = %s", "categorization_source = 'user_override'", "confidence = 1.0"])
                vals.append(payload.category_id)
            if payload.merchant_normalized is not None:
                sets.append("merchant_normalized = %s")
                vals.append(payload.merchant_normalized.strip() or existing.get("merchant_normalized"))
            if payload.notes is not None:
                sets.append("notes = %s")
                vals.append(payload.notes)
            if payload.is_internal_transfer is not None:
                sets.append("is_internal_transfer = %s")
                vals.append(payload.is_internal_transfer)
            if payload.user_dismissed_anomaly is not None:
                sets.append("user_dismissed_anomaly = %s")
                vals.append(payload.user_dismissed_anomaly)
            if payload.move_to_personal:
                sets.append("household_id = null")
            elif payload.move_to_household_id:
                ensure_household_access(conn, auth.user_id, payload.move_to_household_id)
                sets.append("household_id = %s")
                vals.append(payload.move_to_household_id)

            if sets:
                sets.append("updated_at = now()")
                vals.append(tx_id)
                cur.execute(f"update public.transactions set {', '.join(sets)} where id = %s", vals)

            rule_created = False
            if payload.save_rule and payload.category_id:
                pattern = (payload.rule_pattern or existing.get("upi_handle") or existing.get("merchant_normalized") or "").strip().lower()
                if len(pattern) >= 2:
                    match_type = "upi_handle" if "@" in pattern else "contains"
                    cur.execute(
                        """
                        insert into public.merchant_rules (
                          user_id, household_id, pattern, match_type, category_id, clean_merchant_name, priority, is_system
                        ) values (%s, %s, %s, %s, %s, %s, 300, false)
                        """,
                        (
                            None if scope_hid else auth.user_id,
                            scope_hid,
                            pattern,
                            match_type,
                            payload.category_id,
                            payload.merchant_normalized or existing.get("merchant_normalized"),
                        ),
                    )
                    rule_created = True

        if payload.category_id is not None or payload.is_internal_transfer is not None:
            recompute_anomalies_and_persist(conn, auth.user_id, scope_hid)
            recompute_and_store_forecast(conn, auth.user_id, scope_hid, exclude_anomalies=True)

        with conn.cursor() as cur:
            cur.execute("select * from public.transactions where id = %s", (tx_id,))
            tx_out = serialize_row(cur.fetchone())
        cats_by_id, _ = load_category_maps(conn, auth.user_id, tx_out.get("household_id"))
        cat = cats_by_id.get(tx_out.get("category_id"))
        if cat:
            tx_out["category_slug"] = cat["slug"]
            tx_out["category_name"] = cat["name"]
            tx_out["category_color"] = cat["color"]
        conn.commit()
    return {"transaction": tx_out, "rule_created": rule_created}


@router.get("/export")
async def export_transactions_csv(
    household_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    category_id: Optional[str] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    with get_conn(settings) as conn:
        rows = fetch_scope_transactions(conn, auth.user_id, household_id or None)
    filtered = _filter_rows(rows, search, category_id, direction, date_from, date_to, False, False)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Merchant", "Category", "Direction", "Amount (INR)", "UPI Handle", "Reference", "Anomaly", "Notes"])
    for r in filtered:
        writer.writerow([
            r.get("tx_date", ""),
            r.get("merchant_normalized", ""),
            r.get("category_name", ""),
            r.get("direction", ""),
            r.get("amount", 0),
            r.get("upi_handle", "") or "",
            r.get("reference_no", "") or "",
            r.get("anomaly_reason", "") if (r.get("is_anomaly") and not r.get("user_dismissed_anomaly")) else "",
            r.get("notes", "") or "",
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=transactions_export.csv"},
    )
