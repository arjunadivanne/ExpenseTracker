"""Categories and learned merchant rules management endpoints."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import ensure_household_access, load_categories, serialize_row

router = APIRouter(prefix="/api", tags=["categories-and-rules"])


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str = "#0f766e"
    icon: str = "tag"
    kind: str = Field(default="expense", pattern="^(expense|income|transfer)$")
    household_id: Optional[str] = None


class RuleCreateRequest(BaseModel):
    pattern: str = Field(min_length=2, max_length=100)
    match_type: str = Field(default="contains", pattern="^(contains|regex|upi_handle)$")
    category_id: str
    clean_merchant_name: Optional[str] = None
    priority: int = 250
    household_id: Optional[str] = None


@router.get("/categories")
async def get_categories(
    household_id: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    scope_hid = household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        return load_categories(conn, auth.user_id, scope_hid)


@router.post("/categories")
async def create_category(
    payload: CategoryCreateRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    slug = re.sub(r"[^a-z0-9]+", "-", payload.name.strip().lower()).strip("-") or "custom"
    scope_hid = payload.household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        with conn.cursor() as cur:
            cur.execute(
                """
                insert into public.categories (name, slug, icon, color, kind, is_system, user_id, household_id)
                values (%s, %s, %s, %s, %s, false, %s, %s)
                returning *
                """,
                (
                    payload.name.strip(),
                    slug,
                    payload.icon,
                    payload.color,
                    payload.kind,
                    None if scope_hid else auth.user_id,
                    scope_hid,
                ),
            )
            row = serialize_row(cur.fetchone())
        conn.commit()
    return row


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id, user_id, household_id, is_system from public.categories where id = %s", (category_id,))
            row = cur.fetchone()
            if not row or row.get("is_system"):
                raise HTTPException(status_code=404, detail="Custom category not found or is a system category.")
            scope_hid = str(row["household_id"]) if row.get("household_id") else None
            if scope_hid:
                ensure_household_access(conn, auth.user_id, scope_hid)
            elif str(row["user_id"]) != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")
            cur.execute("delete from public.categories where id = %s", (category_id,))
        conn.commit()
    return {"deleted": True, "id": category_id}


@router.get("/rules")
async def list_rules(
    household_id: Optional[str] = Query(default=None),
    include_system: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    scope_hid = household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        scope_cond = "r.household_id = %s" if scope_hid else "(r.household_id is null and r.user_id = %s)"
        where = f"({scope_cond} or r.is_system = true)" if include_system else f"({scope_cond} and r.is_system = false)"
        with conn.cursor() as cur:
            cur.execute(
                f"""
                select
                  r.*,
                  coalesce(c.name, 'Unknown') as category_name,
                  coalesce(c.color, '#64748b') as category_color
                from public.merchant_rules r
                left join public.categories c on c.id = r.category_id
                where {where}
                order by r.priority desc, r.created_at desc
                """,
                (scope_hid if scope_hid else auth.user_id,),
            )
            return [serialize_row(r) for r in cur.fetchall()]


@router.post("/rules")
async def create_rule(
    payload: RuleCreateRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    scope_hid = payload.household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        with conn.cursor() as cur:
            cur.execute(
                """
                insert into public.merchant_rules (
                  user_id, household_id, pattern, match_type, category_id, clean_merchant_name, priority, is_system
                ) values (%s, %s, %s, %s, %s, %s, %s, false)
                returning *
                """,
                (
                    None if scope_hid else auth.user_id,
                    scope_hid,
                    payload.pattern.strip().lower(),
                    payload.match_type,
                    payload.category_id,
                    payload.clean_merchant_name,
                    payload.priority,
                ),
            )
            row = serialize_row(cur.fetchone())
        conn.commit()
    return row


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id, user_id, household_id, is_system from public.merchant_rules where id = %s", (rule_id,))
            row = cur.fetchone()
            if not row or row.get("is_system"):
                raise HTTPException(status_code=404, detail="Rule not found or is a system rule.")
            scope_hid = str(row["household_id"]) if row.get("household_id") else None
            if scope_hid:
                ensure_household_access(conn, auth.user_id, scope_hid)
            elif str(row["user_id"]) != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")
            cur.execute("delete from public.merchant_rules where id = %s", (rule_id,))
        conn.commit()
    return {"deleted": True, "id": rule_id}
