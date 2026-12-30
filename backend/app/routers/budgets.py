"""Monthly total and category budget targets CRUD."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import ensure_household_access, serialize_row

router = APIRouter(prefix="/api/budgets", tags=["budgets"])


class BudgetUpsertRequest(BaseModel):
    household_id: Optional[str] = None
    category_id: Optional[str] = None
    month: str = Field(description="First day of month, YYYY-MM-01")
    amount: float = Field(gt=0)


@router.get("")
async def list_budgets(
    household_id: Optional[str] = Query(default=None),
    month: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    scope_hid = household_id or None
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        clauses = ["b.household_id = %s" if scope_hid else "b.household_id is null and b.user_id = %s"]
        params: list = [scope_hid if scope_hid else auth.user_id]
        if month:
            norm_m = month if len(month) == 10 else f"{month[:7]}-01"
            clauses.append("b.month = %s")
            params.append(norm_m)
        with conn.cursor() as cur:
            cur.execute(
                f"""
                select
                  b.*,
                  coalesce(c.name, 'Total Monthly Budget') as category_name,
                  coalesce(c.color, '#0f766e') as category_color
                from public.monthly_budgets b
                left join public.categories c on c.id = b.category_id
                where {' and '.join(clauses)}
                order by b.month desc
                """,
                params,
            )
            return [serialize_row(r) for r in cur.fetchall()]


@router.post("")
async def upsert_budget(
    payload: BudgetUpsertRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    scope_hid = payload.household_id or None
    norm_month = f"{payload.month[:7]}-01"
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, scope_hid)
        with conn.cursor() as cur:
            scope_clause = "household_id = %s" if scope_hid else "household_id is null and user_id = %s"
            cat_clause = "category_id = %s" if payload.category_id else "category_id is null"
            params = [scope_hid if scope_hid else auth.user_id, norm_month]
            if payload.category_id:
                params.append(payload.category_id)
            cur.execute(
                f"select id from public.monthly_budgets where {scope_clause} and month = %s and {cat_clause}",
                params,
            )
            existing = cur.fetchone()
            if existing:
                cur.execute(
                    "update public.monthly_budgets set amount = %s, updated_at = now() where id = %s returning *",
                    (round(payload.amount, 2), existing["id"]),
                )
            else:
                cur.execute(
                    """
                    insert into public.monthly_budgets (user_id, household_id, category_id, month, amount)
                    values (%s, %s, %s, %s, %s)
                    returning *
                    """,
                    (auth.user_id, scope_hid, payload.category_id, norm_month, round(payload.amount, 2)),
                )
            row = serialize_row(cur.fetchone())
        conn.commit()
    return row


@router.delete("/{budget_id}")
async def delete_budget(
    budget_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id, user_id, household_id from public.monthly_budgets where id = %s", (budget_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Budget not found.")
            scope_hid = str(row["household_id"]) if row.get("household_id") else None
            if scope_hid:
                ensure_household_access(conn, auth.user_id, scope_hid)
            elif str(row["user_id"]) != auth.user_id:
                raise HTTPException(status_code=403, detail="Forbidden.")
            cur.execute("delete from public.monthly_budgets where id = %s", (budget_id,))
        conn.commit()
    return {"deleted": True, "id": budget_id}
