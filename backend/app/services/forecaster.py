"""Next-month spending forecaster with recurring detection and uncertainty bands."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


def _to_date(val: Any) -> date:
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _month_key(d: date) -> Tuple[int, int]:
    return (d.year, d.month)


def _next_month_start(latest: date) -> date:
    if latest.month == 12:
        return date(latest.year + 1, 1, 1)
    return date(latest.year, latest.month + 1, 1)


def _detect_recurring_items(debits: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], set[str]]:
    """Identify monthly recurring merchants (appearing in >= 2 distinct months with low variance)."""
    by_merchant: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for tx in debits:
        m_key = str(tx.get("merchant_normalized") or "").strip().lower()
        if not m_key or m_key == "unknown":
            continue
        by_merchant[m_key].append(tx)

    recurring: List[Dict[str, Any]] = []
    recurring_keys: set[str] = set()

    for m_key, txs in by_merchant.items():
        months = {_month_key(_to_date(t["tx_date"])) for t in txs}
        if len(months) < 2:
            continue

        # Aggregate per month (in case duplicate occurred once) using median per month
        per_month_amt: Dict[Tuple[int, int], float] = {}
        by_m: Dict[Tuple[int, int], List[float]] = defaultdict(list)
        for t in txs:
            by_m[_month_key(_to_date(t["tx_date"]))].append(float(t["amount"]))
        for mk, vals in by_m.items():
            # Recurring bills typically happen once/month -> take median of charges that month
            if len(vals) <= 2:
                per_month_amt[mk] = float(np.median(vals))

        if len(per_month_amt) < 2:
            continue

        vals = list(per_month_amt.values())
        mean_amt = float(np.mean(vals))
        std_amt = float(np.std(vals))
        cv = (std_amt / mean_amt) if mean_amt > 0 else 1.0
        if cv <= 0.25:
            ordered = sorted(txs, key=lambda t: _to_date(t["tx_date"]))
            latest = ordered[-1]
            # Prefer latest amount if consistent
            est_amt = float(latest["amount"])
            last_dt = _to_date(latest["tx_date"])
            recurring.append({
                "merchant": latest.get("merchant_normalized") or m_key.title(),
                "category_slug": latest.get("category_slug") or "uncategorized",
                "category_name": latest.get("category_name") or (latest.get("category_slug") or "Uncategorized").replace("-", " ").title(),
                "estimated_amount": round(est_amt, 2),
                "typical_day": last_dt.day,
                "months_seen": len(per_month_amt),
            })
            recurring_keys.add(m_key)

    recurring.sort(key=lambda r: -r["estimated_amount"])
    return recurring, recurring_keys


def compute_forecast(
    transactions: List[Dict[str, Any]],
    exclude_anomalies: bool = True,
    target_month: Optional[date] = None,
) -> Dict[str, Any]:
    """Compute next month's expected total spend, prediction range, and breakdowns."""
    debits = [
        tx for tx in transactions
        if tx.get("direction") == "debit"
        and not tx.get("is_internal_transfer", False)
        and float(tx.get("amount") or 0) > 0
        and (not exclude_anomalies or not (tx.get("is_anomaly") and not tx.get("user_dismissed_anomaly")))
    ]

    if not debits:
        t_month = target_month or _next_month_start(date.today())
        return {
            "target_month": t_month.isoformat(),
            "exclude_anomalies": exclude_anomalies,
            "predicted_total": 0.0,
            "predicted_low": 0.0,
            "predicted_high": 0.0,
            "confidence_level": "low",
            "recurring_total": 0.0,
            "variable_total": 0.0,
            "category_breakdown": [],
            "recurring_items": [],
            "methodology": {
                "method": "insufficient_data",
                "months_analyzed": 0,
                "note": "Upload at least one bank or UPI statement to generate a spending forecast.",
            },
        }

    dates = [_to_date(tx["tx_date"]) for tx in debits]
    latest_date = max(dates)
    t_month = target_month or _next_month_start(latest_date)
    next_month_days = calendar.monthrange(t_month.year, t_month.month)[1]

    # Detect recurring fixed commitments
    recurring_items, recurring_keys = _detect_recurring_items(debits)
    recurring_total = sum(r["estimated_amount"] for r in recurring_items)

    # Group variable spending by (year, month) and category
    months_seen = sorted({_month_key(d) for d in dates})
    n_months = len(months_seen)

    var_by_month_cat: Dict[Tuple[int, int], Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    total_by_month: Dict[Tuple[int, int], float] = defaultdict(float)
    cat_labels: Dict[str, str] = {}
    cat_colors: Dict[str, str] = {}

    for tx in debits:
        mk = _month_key(_to_date(tx["tx_date"]))
        amt = float(tx["amount"])
        slug = str(tx.get("category_slug") or "uncategorized")
        cat_labels[slug] = str(tx.get("category_name") or slug.replace("-", " ").title())
        if tx.get("category_color"):
            cat_colors[slug] = str(tx["category_color"])
        total_by_month[mk] += amt
        m_key = str(tx.get("merchant_normalized") or "").strip().lower()
        if m_key not in recurring_keys:
            var_by_month_cat[mk][slug] += amt

    # Choose weighting strategy based on history depth
    if n_months >= 3:
        method = "ewma_plus_recurring"
        confidence_level = "high"
        alpha = 0.5
        raw_weights = [(1 - alpha) ** (n_months - 1 - i) for i in range(n_months)]
        w_sum = sum(raw_weights)
        weights = [w / w_sum for w in raw_weights]
        avg_days = float(np.mean([calendar.monthrange(y, m)[1] for y, m in months_seen]))
        day_factor = next_month_days / avg_days if avg_days > 0 else 1.0
        note = f"Based on {n_months} months using recency-weighted moving average (EWMA) + {len(recurring_items)} recurring bill(s)."
        band_pct = 0.14
    elif n_months == 2:
        method = "weighted_two_month_plus_recurring"
        confidence_level = "medium"
        weights = [0.4, 0.6]
        day_factor = 1.0
        note = f"Based on 2 months (60% latest / 40% prior) + {len(recurring_items)} recurring bill(s). Upload 1 more month for higher accuracy."
        band_pct = 0.20
    else:
        method = "single_month_run_rate"
        confidence_level = "low"
        weights = [1.0]
        # Scale up only if latest month looks significantly incomplete (latest date < day 22)
        y, m = months_seen[0]
        days_in_m = calendar.monthrange(y, m)[1]
        earliest_d = min(d.day for d in dates)
        observed_span = max(latest_date.day - earliest_d + 1, 1)
        if observed_span < 22:
            day_factor = min(days_in_m / observed_span, 3.0)
            note = f"Projected from {observed_span} day(s) of data. Upload 2–3 months of statements to sharpen this estimate."
        else:
            day_factor = 1.0
            note = "Based on 1 month of spending. Upload 2–3 more months to improve accuracy and detect recurring bills."
        band_pct = 0.28

    # Category-level variable forecast
    all_cats = sorted({
        slug
        for mk in months_seen
        for slug in var_by_month_cat[mk].keys()
    } | {r["category_slug"] for r in recurring_items})

    cat_var_forecast: Dict[str, float] = defaultdict(float)
    for slug in all_cats:
        series = [var_by_month_cat[mk].get(slug, 0.0) for mk in months_seen]
        weighted = sum(w * v for w, v in zip(weights, series))
        cat_var_forecast[slug] = max(0.0, weighted * day_factor)

    variable_total = sum(cat_var_forecast.values())
    predicted_total = recurring_total + variable_total

    # Uncertainty band from historical variance + minimum percentage band
    monthly_totals = [total_by_month[mk] for mk in months_seen]
    if len(monthly_totals) >= 2:
        hist_std = float(np.std(monthly_totals))
        half_width = max(1.0 * hist_std, band_pct * variable_total)
    else:
        half_width = band_pct * predicted_total

    predicted_low = max(recurring_total, predicted_total - half_width)
    predicted_high = predicted_total + half_width

    # Build category breakdown combining recurring + variable per category
    rec_by_cat: Dict[str, float] = defaultdict(float)
    for r in recurring_items:
        rec_by_cat[r["category_slug"]] += r["estimated_amount"]

    latest_mk = months_seen[-1]
    breakdown: List[Dict[str, Any]] = []
    for slug in all_cats:
        proj = cat_var_forecast[slug] + rec_by_cat[slug]
        if proj <= 0:
            continue
        hist_cat_totals = [
            var_by_month_cat[mk].get(slug, 0.0) + (rec_by_cat[slug] if mk == latest_mk else rec_by_cat[slug])
            for mk in months_seen
        ]
        # Compute accurate last month total for category
        last_actual = sum(
            float(tx["amount"])
            for tx in debits
            if _month_key(_to_date(tx["tx_date"])) == latest_mk
            and str(tx.get("category_slug") or "uncategorized") == slug
        )
        avg_actual = float(np.mean(hist_cat_totals)) if hist_cat_totals else 0.0
        breakdown.append({
            "category_slug": slug,
            "category_name": cat_labels.get(slug, slug.replace("-", " ").title()),
            "color": cat_colors.get(slug, "#64748b"),
            "predicted_amount": round(proj, 2),
            "recurring_amount": round(rec_by_cat[slug], 2),
            "variable_amount": round(cat_var_forecast[slug], 2),
            "last_month_actual": round(last_actual, 2),
            "historical_avg": round(avg_actual, 2),
        })

    breakdown.sort(key=lambda b: -b["predicted_amount"])

    return {
        "target_month": t_month.isoformat(),
        "exclude_anomalies": exclude_anomalies,
        "predicted_total": round(predicted_total, 2),
        "predicted_low": round(predicted_low, 2),
        "predicted_high": round(predicted_high, 2),
        "confidence_level": confidence_level,
        "recurring_total": round(recurring_total, 2),
        "variable_total": round(variable_total, 2),
        "category_breakdown": breakdown,
        "recurring_items": recurring_items,
        "methodology": {
            "method": method,
            "months_analyzed": n_months,
            "exclude_anomalies": exclude_anomalies,
            "note": note,
        },
    }
