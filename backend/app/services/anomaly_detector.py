"""Explainable multi-signal anomaly detector for debit transactions.

Signals:
  1. possible_duplicate   — same merchant + exact amount within 48 hours (distinct ref/row)
  2. subscription_jump    — monthly recurring merchant jumped > 15% (and >= ₹50) vs prior median
  3. category_spike       — Modified Z-score (Median/MAD) > 3.5 AND >= max(2.5 * median, ₹500)
  4. new_large_merchant   — first-ever debit to merchant >= max(2 * median_debit, ₹2,000)
  5. global_outlier       — Tukey upper fence Q3 + 2.5 * IQR (min ₹2,000, >= 10 debits)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

import numpy as np


def _to_date(val: Any) -> date:
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _fmt_inr(amount: float) -> str:
    return f"₹{amount:,.0f}"


def _mad(values: List[float]) -> float:
    if not values:
        return 0.0
    arr = np.array(values, dtype=float)
    med = float(np.median(arr))
    return float(np.median(np.abs(arr - med)))


def detect_anomalies(transactions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Evaluate all non-transfer debits and attach anomaly metadata.

    Respects `user_dismissed_anomaly=True` by leaving dismissed flags suppressed.
    Returns list of updated dicts containing id (if present) and anomaly fields.
    """
    debits = [
        tx for tx in transactions
        if tx.get("direction") == "debit"
        and not tx.get("is_internal_transfer", False)
        and float(tx.get("amount") or 0) > 0
    ]

    # Reset non-dismissed flags prior to fresh computation
    for tx in transactions:
        if not tx.get("user_dismissed_anomaly", False):
            tx["is_anomaly"] = False
            tx["anomaly_score"] = 0.0
            tx["anomaly_kind"] = None
            tx["anomaly_reason"] = None

    if not debits:
        return transactions

    all_amounts = [float(tx["amount"]) for tx in debits]
    global_median = float(np.median(all_amounts))
    q1 = float(np.percentile(all_amounts, 25))
    q3 = float(np.percentile(all_amounts, 75))
    iqr = max(q3 - q1, 0.0)
    iqr_upper = q3 + 2.5 * iqr

    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_merchant: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for tx in debits:
        cat_key = str(tx.get("category_slug") or tx.get("category_id") or "uncategorized")
        by_category[cat_key].append(tx)
        m_key = str(tx.get("merchant_normalized") or "").strip().lower()
        if m_key and m_key != "unknown":
            by_merchant[m_key].append(tx)

    def _set_flag(tx: Dict[str, Any], kind: str, score: float, reason: str) -> None:
        if tx.get("user_dismissed_anomaly", False):
            return
        if score > float(tx.get("anomaly_score") or 0):
            tx["is_anomaly"] = True
            tx["anomaly_score"] = round(min(score, 10.0), 2)
            tx["anomaly_kind"] = kind
            tx["anomaly_reason"] = reason

    # 1. Possible duplicate charges within 48 hours
    for m_key, m_txs in by_merchant.items():
        if len(m_txs) < 2:
            continue
        ordered = sorted(m_txs, key=lambda t: _to_date(t["tx_date"]))
        for i in range(1, len(ordered)):
            prev_tx = ordered[i - 1]
            curr_tx = ordered[i]
            days_gap = abs((_to_date(curr_tx["tx_date"]) - _to_date(prev_tx["tx_date"])).days)
            if days_gap <= 2 and round(float(curr_tx["amount"]), 2) == round(float(prev_tx["amount"]), 2):
                amt = float(curr_tx["amount"])
                if amt >= 100:  # ignore tiny repeated chai/bus fares
                    label = curr_tx.get("merchant_normalized") or m_key.title()
                    gap_text = "on the same day" if days_gap == 0 else f"within {days_gap} day(s)"
                    _set_flag(
                        curr_tx,
                        "possible_duplicate",
                        8.5,
                        f"Possible duplicate: paid {_fmt_inr(amt)} to {label} twice {gap_text}.",
                    )

    # 2. Subscription / recurring price jump (>15% and >= ₹50)
    for m_key, m_txs in by_merchant.items():
        if len(m_txs) < 3:
            continue
        ordered = sorted(m_txs, key=lambda t: _to_date(t["tx_date"]))
        # Check monthly cadence roughly 22-40 days between consecutive charges
        gaps = [(_to_date(ordered[i]["tx_date"]) - _to_date(ordered[i - 1]["tx_date"])).days for i in range(1, len(ordered))]
        monthly_gaps = [g for g in gaps if 20 <= g <= 42]
        if len(monthly_gaps) >= max(1, len(gaps) - 1):
            prior_amts = [float(t["amount"]) for t in ordered[:-1]]
            prior_med = float(np.median(prior_amts))
            latest = ordered[-1]
            latest_amt = float(latest["amount"])
            if prior_med > 0 and latest_amt >= prior_med * 1.15 and (latest_amt - prior_med) >= 50:
                pct = ((latest_amt - prior_med) / prior_med) * 100
                label = latest.get("merchant_normalized") or m_key.title()
                _set_flag(
                    latest,
                    "subscription_jump",
                    7.2,
                    f"Recurring charge from {label} jumped {pct:.0f}% ({_fmt_inr(prior_med)} → {_fmt_inr(latest_amt)}).",
                )

    # 3. Category spike (Modified Z-score using Median & MAD)
    for cat_key, c_txs in by_category.items():
        if cat_key in ("rent", "investments", "transfer"):
            continue
        if len(c_txs) < 4:
            continue
        for tx in c_txs:
            amt = float(tx["amount"])
            others = [float(o["amount"]) for o in c_txs if o is not tx]
            if len(others) < 3:
                continue
            med = float(np.median(others))
            mad = _mad(others)
            min_threshold = max(2.5 * med, 500.0)
            if amt < min_threshold:
                continue
            if mad > 0:
                mod_z = 0.6745 * (amt - med) / mad
            else:
                mod_z = (amt / med) * 2.0 if med > 0 else 0.0
            if mod_z > 3.5:
                cat_name = tx.get("category_name") or cat_key.replace("-", " ").title()
                mult = amt / med if med > 0 else 0
                _set_flag(
                    tx,
                    "category_spike",
                    min(4.0 + mod_z * 0.5, 9.5),
                    f"{_fmt_inr(amt)} in {cat_name} is {mult:.1f}x your typical {_fmt_inr(med)} spend in this category.",
                )

    # 4. New large merchant (first-ever debit to this merchant)
    if len(debits) >= 6:
        new_merchant_floor = max(global_median * 2.0, 2000.0)
        for m_key, m_txs in by_merchant.items():
            if len(m_txs) != 1:
                continue
            tx = m_txs[0]
            cat_slug = str(tx.get("category_slug") or "").lower()
            if cat_slug in ("rent", "investments", "transfer"):
                continue
            amt = float(tx["amount"])
            if amt >= new_merchant_floor:
                label = tx.get("merchant_normalized") or m_key.title()
                _set_flag(
                    tx,
                    "new_large_merchant",
                    6.0 + min(amt / max(new_merchant_floor, 1.0), 3.0),
                    f"First payment to {label} ({_fmt_inr(amt)}) is larger than most of your typical spends.",
                )

    # 5. Global outlier (Tukey IQR upper fence)
    if len(debits) >= 10:
        global_floor = max(iqr_upper, 2000.0)
        for tx in debits:
            cat_slug = str(tx.get("category_slug") or "").lower()
            if cat_slug in ("rent", "investments", "transfer"):
                continue
            amt = float(tx["amount"])
            if amt > global_floor:
                _set_flag(
                    tx,
                    "global_outlier",
                    5.5 + min((amt - global_floor) / max(global_floor, 1.0), 4.0),
                    f"{_fmt_inr(amt)} is unusually high compared to your normal transaction range.",
                )

    return transactions
