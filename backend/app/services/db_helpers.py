"""Helper functions for direct PostgreSQL queries scoped by Personal or Household."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.db import get_conn
from app.services.anomaly_detector import detect_anomalies
from app.services.categorizer import RuleItem
from app.services.forecaster import compute_forecast


def serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Postgres UUID/Decimal/date/datetime values into JSON-safe Python primitives."""
    out: Dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, Decimal):
            out[k] = float(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, date):
            out[k] = v.isoformat()
        elif hasattr(v, "hex"):  # uuid.UUID
            out[k] = str(v)
        else:
            out[k] = v
    return out


def ensure_household_access(conn, user_id: str, household_id: Optional[str]) -> Optional[str]:
    """Verify caller belongs to the household; raises 403 otherwise."""
    if not household_id:
        return None
    with conn.cursor() as cur:
        cur.execute(
            "select role from public.household_members where household_id = %s and user_id = %s",
            (household_id, user_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=403, detail="You are not a member of this household.")
        return row["role"]


def _scope_sql(alias: str, user_id: str, household_id: Optional[str]) -> tuple[str, list]:
    prefix = f"{alias}." if alias else ""
    if household_id:
        return f"{prefix}household_id = %s", [household_id]
    return f"{prefix}household_id is null and {prefix}user_id = %s", [user_id]


def load_categories(conn, user_id: str, household_id: Optional[str]) -> List[Dict[str, Any]]:
    with conn.cursor() as cur:
        if household_id:
            cur.execute(
                """
                select * from public.categories
                where is_system = true or household_id = %s
                order by name
                """,
                (household_id,),
            )
        else:
            cur.execute(
                """
                select * from public.categories
                where is_system = true or (household_id is null and user_id = %s)
                order by name
                """,
                (user_id,),
            )
        return [serialize_row(r) for r in cur.fetchall()]


def load_category_maps(
    conn, user_id: str, household_id: Optional[str]
) -> tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    cats = load_categories(conn, user_id, household_id)
    by_id = {c["id"]: c for c in cats}
    by_slug: Dict[str, Dict[str, Any]] = {}
    for c in sorted(cats, key=lambda x: (0 if x.get("is_system") else 1)):
        by_slug[c["slug"]] = c
    return by_id, by_slug


def load_rules(conn, user_id: str, household_id: Optional[str]) -> List[RuleItem]:
    cats_by_id, _ = load_category_maps(conn, user_id, household_id)
    with conn.cursor() as cur:
        if household_id:
            cur.execute(
                """
                select * from public.merchant_rules
                where is_system = true or household_id = %s
                order by priority desc
                """,
                (household_id,),
            )
        else:
            cur.execute(
                """
                select * from public.merchant_rules
                where is_system = true or (household_id is null and user_id = %s)
                order by priority desc
                """,
                (user_id,),
            )
        rows = cur.fetchall()

    items: List[RuleItem] = []
    for r in rows:
        cat = cats_by_id.get(str(r.get("category_id")))
        if not cat:
            continue
        items.append(
            RuleItem(
                pattern=r["pattern"],
                match_type=r["match_type"],
                category_slug=cat["slug"],
                clean_merchant_name=r.get("clean_merchant_name"),
                priority=int(r.get("priority") or 100),
                is_system=bool(r.get("is_system")),
            )
        )
    return items


def load_ai_cache(conn) -> Dict[str, Dict[str, Any]]:
    try:
        with conn.cursor() as cur:
            cur.execute("select * from public.ai_merchant_cache limit 2000")
            return {r["normalized_key"]: serialize_row(r) for r in cur.fetchall()}
    except Exception:
        return {}


def fetch_scope_transactions(
    conn,
    user_id: str,
    household_id: Optional[str],
    limit: int = 5000,
) -> List[Dict[str, Any]]:
    ensure_household_access(conn, user_id, household_id)
    where_sql, params = _scope_sql("t", user_id, household_id)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            select
              t.*,
              coalesce(c.slug, 'uncategorized') as category_slug,
              coalesce(c.name, 'Uncategorized') as category_name,
              coalesce(c.color, '#64748b') as category_color,
              coalesce(c.icon, 'help-circle') as category_icon,
              u.full_name as member_name
            from public.transactions t
            left join public.categories c on c.id = t.category_id
            left join public.users u on u.id = t.user_id
            where {where_sql}
            order by t.tx_date desc, t.created_at desc
            limit %s
            """,
            (*params, limit),
        )
        return [serialize_row(r) for r in cur.fetchall()]


def recompute_anomalies_and_persist(conn, user_id: str, household_id: Optional[str]) -> int:
    txs = fetch_scope_transactions(conn, user_id, household_id)
    if not txs:
        return 0
    before = {
        t["id"]: (
            bool(t.get("is_anomaly")),
            float(t.get("anomaly_score") or 0),
            t.get("anomaly_kind"),
            t.get("anomaly_reason"),
        )
        for t in txs
    }
    detect_anomalies(txs)
    changed = 0
    with conn.cursor() as cur:
        for t in txs:
            if t.get("user_dismissed_anomaly"):
                continue
            new_state = (
                bool(t.get("is_anomaly")),
                float(t.get("anomaly_score") or 0),
                t.get("anomaly_kind"),
                t.get("anomaly_reason"),
            )
            if new_state != before.get(t["id"]):
                cur.execute(
                    """
                    update public.transactions
                    set is_anomaly = %s, anomaly_score = %s, anomaly_kind = %s, anomaly_reason = %s, updated_at = now()
                    where id = %s
                    """,
                    (*new_state, t["id"]),
                )
                changed += 1
    return changed


def recompute_and_store_forecast(
    conn,
    user_id: str,
    household_id: Optional[str],
    exclude_anomalies: bool = True,
) -> Dict[str, Any]:
    txs = fetch_scope_transactions(conn, user_id, household_id)
    fc = compute_forecast(txs, exclude_anomalies=exclude_anomalies)
    try:
        where_sql, params = _scope_sql("", user_id, household_id)
        with conn.cursor() as cur:
            cur.execute(
                f"delete from public.forecasts where {where_sql} and target_month = %s and exclude_anomalies = %s",
                (*params, fc["target_month"], exclude_anomalies),
            )
            cur.execute(
                """
                insert into public.forecasts (
                  user_id, household_id, target_month, exclude_anomalies,
                  predicted_total, predicted_low, predicted_high, confidence_level,
                  recurring_total, variable_total, category_breakdown, recurring_items, methodology
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)
                """,
                (
                    user_id,
                    household_id,
                    fc["target_month"],
                    exclude_anomalies,
                    fc["predicted_total"],
                    fc["predicted_low"],
                    fc["predicted_high"],
                    fc["confidence_level"],
                    fc["recurring_total"],
                    fc["variable_total"],
                    json.dumps(fc["category_breakdown"]),
                    json.dumps(fc["recurring_items"]),
                    json.dumps(fc["methodology"]),
                ),
            )
    except Exception:
        pass
    return fc


def get_existing_fingerprints(conn, user_id: str, household_id: Optional[str]) -> set[str]:
    where_sql, params = _scope_sql("", user_id, household_id)
    with conn.cursor() as cur:
        cur.execute(f"select tx_fingerprint from public.transactions where {where_sql}", params)
        return {r["tx_fingerprint"] for r in cur.fetchall() if r.get("tx_fingerprint")}


__all__ = [
    "get_conn",
    "serialize_row",
    "ensure_household_access",
    "load_categories",
    "load_category_maps",
    "load_rules",
    "load_ai_cache",
    "fetch_scope_transactions",
    "recompute_anomalies_and_persist",
    "recompute_and_store_forecast",
    "get_existing_fingerprints",
]
