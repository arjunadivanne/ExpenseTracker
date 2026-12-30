"""Statement upload preview, confirm import, history list, and batch rollback."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.categorizer import categorize_transactions
from app.services.db_helpers import (
    ensure_household_access,
    get_existing_fingerprints,
    load_ai_cache,
    load_category_maps,
    load_rules,
    recompute_anomalies_and_persist,
    recompute_and_store_forecast,
    serialize_row,
)
from app.services.dedup import count_duplicates, mark_internal_transfers
from app.services.parsers.base import StatementParseError
from app.services.parsers.registry import parse_statement

router = APIRouter(prefix="/api/statements", tags=["statements"])


class ConfirmTransactionItem(BaseModel):
    tx_date: str
    tx_time: Optional[str] = None
    description_raw: str
    merchant_normalized: str = "Unknown"
    merchant_key: Optional[str] = None
    upi_handle: Optional[str] = None
    reference_no: Optional[str] = None
    amount: float = Field(gt=0)
    direction: str = Field(pattern="^(debit|credit)$")
    balance: Optional[float] = None
    tx_fingerprint: str
    category_slug: str = "uncategorized"
    categorization_source: str = "default"
    confidence: float = 0.0
    is_internal_transfer: bool = False


class StatementConfirmRequest(BaseModel):
    file_name: str
    file_hash: str
    file_type: str = Field(pattern="^(csv|xlsx|xls|pdf)$")
    source_institution: str = "unknown"
    household_id: Optional[str] = None
    transactions: List[ConfirmTransactionItem]


@router.post("/preview")
async def preview_statement(
    file: UploadFile = File(...),
    institution: Optional[str] = Form(default="auto"),
    household_id: Optional[str] = Form(default=None),
    column_mapping: Optional[str] = Form(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_mb} MB limit.",
        )

    mapping_dict: Optional[Dict[str, int]] = None
    if column_mapping:
        try:
            raw_map = json.loads(column_mapping)
            mapping_dict = {k: int(v) for k, v in raw_map.items() if v is not None and str(v) != ""}
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column_mapping JSON: {exc}") from exc

    file_hash = hashlib.sha256(content).hexdigest()
    try:
        result = parse_statement(
            filename=file.filename or "statement.csv",
            content=content,
            institution_hint=institution,
            column_mapping=mapping_dict,
        )
    except StatementParseError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc

    if result.needs_column_mapping:
        return {
            "needs_column_mapping": True,
            "file_name": file.filename,
            "file_hash": file_hash,
            "file_type": result.file_type,
            "source_institution": result.source_institution,
            "detected_columns": result.detected_columns,
            "sample_rows": result.sample_rows,
            "warnings": result.warnings,
            "transactions": [],
        }

    scope_hid = household_id or None
    tx_dicts = [t.to_dict() for t in result.transactions]

    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        rules = load_rules(conn, auth.user_id, scope_hid)
        ai_cache = load_ai_cache(conn)
        existing_fps = get_existing_fingerprints(conn, auth.user_id, scope_hid)

    categorize_transactions(tx_dicts, rules=rules, ai_cache=ai_cache, settings=settings, allow_ai=False)

    for idx in mark_internal_transfers(tx_dicts):
        tx_dicts[idx]["is_internal_transfer"] = True

    dup_count, dup_set = count_duplicates([t["tx_fingerprint"] for t in tx_dicts], existing_fps)
    for t in tx_dicts:
        t["is_duplicate"] = t["tx_fingerprint"] in dup_set

    dates = sorted(t["tx_date"] for t in tx_dicts) if tx_dicts else []
    return {
        "needs_column_mapping": False,
        "file_name": file.filename,
        "file_hash": file_hash,
        "file_type": result.file_type,
        "source_institution": result.source_institution,
        "row_count": len(tx_dicts),
        "new_count": len(tx_dicts) - dup_count,
        "duplicate_count": dup_count,
        "period_start": dates[0] if dates else None,
        "period_end": dates[-1] if dates else None,
        "warnings": result.warnings,
        "transactions": tx_dicts,
    }


@router.post("/confirm")
async def confirm_statement_import(
    payload: StatementConfirmRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    if not payload.transactions:
        raise HTTPException(status_code=400, detail="No transactions to import.")

    scope_hid = payload.household_id or None

    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        existing_fps = get_existing_fingerprints(conn, auth.user_id, scope_hid)

        seen_in_batch: set[str] = set()
        to_import: List[Dict[str, Any]] = []
        duplicate_count = 0

        for item in payload.transactions:
            if item.tx_fingerprint in existing_fps or item.tx_fingerprint in seen_in_batch:
                duplicate_count += 1
                continue
            seen_in_batch.add(item.tx_fingerprint)
            to_import.append(item.model_dump())

        if to_import and settings.ai_enabled:
            rules = load_rules(conn, auth.user_id, scope_hid)
            ai_cache = load_ai_cache(conn)
            _, new_cache = categorize_transactions(
                to_import, rules=rules, ai_cache=ai_cache, settings=settings, allow_ai=True
            )
            with conn.cursor() as cur:
                for key, entry in new_cache.items():
                    cur.execute(
                        """
                        insert into public.ai_merchant_cache (normalized_key, clean_merchant_name, category_slug, confidence)
                        values (%s, %s, %s, %s)
                        on conflict (normalized_key) do update
                        set clean_merchant_name = excluded.clean_merchant_name,
                            category_slug = excluded.category_slug,
                            confidence = excluded.confidence,
                            updated_at = now()
                        """,
                        (key, entry["clean_merchant_name"], entry["category_slug"], entry["confidence"]),
                    )

        dates = sorted(t["tx_date"] for t in payload.transactions)
        with conn.cursor() as cur:
            cur.execute(
                """
                insert into public.statements (
                  user_id, household_id, source_institution, file_name, file_hash,
                  file_type, row_count, imported_count, duplicate_count, status,
                  period_start, period_end
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'imported', %s, %s)
                returning *
                """,
                (
                    auth.user_id,
                    scope_hid,
                    payload.source_institution,
                    payload.file_name,
                    payload.file_hash,
                    payload.file_type,
                    len(payload.transactions),
                    len(to_import),
                    duplicate_count,
                    dates[0] if dates else None,
                    dates[-1] if dates else None,
                ),
            )
            stmt_row = serialize_row(cur.fetchone())

            _, cats_by_slug = load_category_maps(conn, auth.user_id, scope_hid)
            default_cat = cats_by_slug.get("uncategorized")
            default_cat_id = default_cat["id"] if default_cat else None

            for t in to_import:
                cat = cats_by_slug.get(t.get("category_slug") or "uncategorized")
                cur.execute(
                    """
                    insert into public.transactions (
                      statement_id, user_id, household_id, tx_date, tx_time,
                      description_raw, merchant_normalized, upi_handle, reference_no,
                      amount, direction, balance, category_id, categorization_source,
                      confidence, is_internal_transfer, tx_fingerprint
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict do nothing
                    """,
                    (
                        stmt_row["id"],
                        auth.user_id,
                        scope_hid,
                        t["tx_date"],
                        t.get("tx_time"),
                        t["description_raw"],
                        t.get("merchant_normalized") or "Unknown",
                        t.get("upi_handle"),
                        t.get("reference_no"),
                        round(float(t["amount"]), 2),
                        t["direction"],
                        round(float(t["balance"]), 2) if t.get("balance") is not None else None,
                        cat["id"] if cat else default_cat_id,
                        t.get("categorization_source") or "default",
                        float(t.get("confidence") or 0.0),
                        bool(t.get("is_internal_transfer", False)),
                        t["tx_fingerprint"],
                    ),
                )

        recompute_anomalies_and_persist(conn, auth.user_id, scope_hid)
        forecast = recompute_and_store_forecast(conn, auth.user_id, scope_hid, exclude_anomalies=True)
        conn.commit()

    return {
        "statement": stmt_row,
        "imported_count": len(to_import),
        "duplicate_count": duplicate_count,
        "forecast_summary": {
            "predicted_total": forecast["predicted_total"],
            "confidence_level": forecast["confidence_level"],
        },
    }


@router.get("")
async def list_statements(
    household_id: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    scope_hid = household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        with conn.cursor() as cur:
            if scope_hid:
                cur.execute(
                    "select * from public.statements where household_id = %s order by created_at desc limit 100",
                    (scope_hid,),
                )
            else:
                cur.execute(
                    "select * from public.statements where household_id is null and user_id = %s order by created_at desc limit 100",
                    (auth.user_id,),
                )
            return [serialize_row(r) for r in cur.fetchall()]


@router.delete("/{statement_id}")
async def delete_statement(
    statement_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id, user_id, household_id from public.statements where id = %s", (statement_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Statement not found.")
            scope_hid = str(row["household_id"]) if row.get("household_id") else None
            if scope_hid:
                role = ensure_household_access(conn, auth.user_id, scope_hid)
                if str(row["user_id"]) != auth.user_id and role != "owner":
                    raise HTTPException(status_code=403, detail="Only the uploader or household owner can delete this statement.")
            elif str(row["user_id"]) != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")
            cur.execute("delete from public.statements where id = %s", (statement_id,))
        recompute_anomalies_and_persist(conn, auth.user_id, scope_hid)
        recompute_and_store_forecast(conn, auth.user_id, scope_hid, exclude_anomalies=True)
        conn.commit()
    return {"deleted": True, "id": statement_id}
