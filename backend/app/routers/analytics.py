"""Dashboard KPIs, category breakdown, and monthly spending trend analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import fetch_scope_transactions
from app.services.forecaster import compute_forecast

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
async def get_dashboard_summary(
    household_id: Optional[str] = Query(default=None),
    month: Optional[str] = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        rows = fetch_scope_transactions(conn, auth.user_id, household_id or None)
    non_transfer = [r for r in rows if not r.get("is_internal_transfer")]

    if not non_transfer:
        empty_fc = compute_forecast([], exclude_anomalies=True)
        return {
            "has_data": False,
            "active_month": date.today().strftime("%Y-%m"),
            "total_spent": 0.0,
            "total_income": 0.0,
            "net_cashflow": 0.0,
            "transaction_count": 0,
            "anomaly_count": 0,
            "uncategorized_count": 0,
            "category_breakdown": [],
            "monthly_trend": [],
            "recent_anomalies": [],
            "upcoming_recurring": [],
            "forecast": empty_fc,
        }

    available_months = sorted({str(r.get("tx_date") or "")[:7] for r in non_transfer if r.get("tx_date")})
    active_month = month if month and month in available_months else available_months[-1]

    month_rows = [r for r in non_transfer if str(r.get("tx_date") or "")[:7] == active_month]
    month_debits = [r for r in month_rows if r.get("direction") == "debit"]
    month_credits = [r for r in month_rows if r.get("direction") == "credit"]

    total_spent = sum(float(r.get("amount") or 0) for r in month_debits)
    total_income = sum(float(r.get("amount") or 0) for r in month_credits)

    cat_totals: Dict[str, Dict[str, Any]] = {}
    for r in month_debits:
        slug = r.get("category_slug") or "uncategorized"
        if slug not in cat_totals:
            cat_totals[slug] = {
                "category_slug": slug,
                "category_name": r.get("category_name") or "Uncategorized",
                "color": r.get("category_color") or "#64748b",
                "amount": 0.0,
                "count": 0,
            }
        cat_totals[slug]["amount"] += float(r.get("amount") or 0)
        cat_totals[slug]["count"] += 1

    cat_breakdown: List[Dict[str, Any]] = sorted(cat_totals.values(), key=lambda x: -x["amount"])
    for c in cat_breakdown:
        c["amount"] = round(c["amount"], 2)
        c["percentage"] = round((c["amount"] / total_spent) * 100, 1) if total_spent > 0 else 0.0

    by_month_spend: Dict[str, float] = defaultdict(float)
    by_month_income: Dict[str, float] = defaultdict(float)
    for r in non_transfer:
        mk = str(r.get("tx_date") or "")[:7]
        if not mk:
            continue
        amt = float(r.get("amount") or 0)
        if r.get("direction") == "debit":
            by_month_spend[mk] += amt
        else:
            by_month_income[mk] += amt

    monthly_trend = [
        {"month": mk, "spent": round(by_month_spend[mk], 2), "income": round(by_month_income[mk], 2)}
        for mk in available_months[-6:]
    ]

    anomalies = [r for r in non_transfer if r.get("is_anomaly") and not r.get("user_dismissed_anomaly")]
    anomalies.sort(key=lambda r: -float(r.get("anomaly_score") or 0))
    uncat_count = sum(1 for r in non_transfer if r.get("category_slug") == "uncategorized")
    forecast = compute_forecast(non_transfer, exclude_anomalies=True)

    return {
        "has_data": True,
        "active_month": active_month,
        "available_months": available_months,
        "total_spent": round(total_spent, 2),
        "total_income": round(total_income, 2),
        "net_cashflow": round(total_income - total_spent, 2),
        "transaction_count": len(month_rows),
        "anomaly_count": len(anomalies),
        "uncategorized_count": uncat_count,
        "category_breakdown": cat_breakdown,
        "monthly_trend": monthly_trend,
        "recent_anomalies": anomalies[:5],
        "upcoming_recurring": forecast.get("recurring_items", [])[:6],
        "forecast": forecast,
    }
