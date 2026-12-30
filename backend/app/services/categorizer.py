"""Hybrid categorization engine: user rules -> system rules -> AI cache -> optional Gemini -> default."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuleItem:
    pattern: str
    match_type: str  # "contains" | "regex" | "upi_handle"
    category_slug: str
    clean_merchant_name: Optional[str]
    priority: int
    is_system: bool


# Built-in fallback rules for offline/unit-test usage when DB rules aren't passed
BUILTIN_SYSTEM_RULES: List[RuleItem] = [
    RuleItem("swiggy instamart", "contains", "groceries", "Swiggy Instamart", 220, True),
    RuleItem("swiggy", "contains", "food", "Swiggy", 200, True),
    RuleItem("zomato", "contains", "food", "Zomato", 200, True),
    RuleItem("chai point", "contains", "food", "Chai Point", 190, True),
    RuleItem("tiffins", "contains", "food", None, 130, True),
    RuleItem("blinkit", "contains", "groceries", "Blinkit", 210, True),
    RuleItem("zepto", "contains", "groceries", "Zepto", 210, True),
    RuleItem("bigbasket", "contains", "groceries", "BigBasket", 210, True),
    RuleItem("dmart", "contains", "groceries", "DMart", 210, True),
    RuleItem("uber", "contains", "transport", "Uber", 200, True),
    RuleItem("rapido", "contains", "transport", "Rapido", 200, True),
    RuleItem("ola", "contains", "transport", "Ola", 190, True),
    RuleItem("fastag", "contains", "transport", "FASTag", 200, True),
    RuleItem("airtel", "contains", "bills", "Airtel", 200, True),
    RuleItem("jiofiber", "contains", "bills", "JioFiber", 210, True),
    RuleItem("bescom", "contains", "bills", "BESCOM Electricity", 210, True),
    RuleItem("amazon", "contains", "shopping", "Amazon", 200, True),
    RuleItem("flipkart", "contains", "shopping", "Flipkart", 200, True),
    RuleItem("myntra", "contains", "shopping", "Myntra", 200, True),
    RuleItem("netflix", "contains", "subscriptions", "Netflix", 220, True),
    RuleItem("spotify", "contains", "subscriptions", "Spotify", 220, True),
    RuleItem("hotstar", "contains", "subscriptions", "Disney+ Hotstar", 220, True),
    RuleItem("nobroker", "contains", "rent", "NoBroker", 200, True),
    RuleItem("house rent", "contains", "rent", "House Rent", 200, True),
    RuleItem("apollo pharmacy", "contains", "health", "Apollo Pharmacy", 210, True),
    RuleItem("pharmeasy", "contains", "health", "PharmEasy", 210, True),
    RuleItem("bookmyshow", "contains", "entertainment", "BookMyShow", 210, True),
    RuleItem("indigo", "contains", "travel", "IndiGo", 200, True),
    RuleItem("irctc", "contains", "travel", "IRCTC", 210, True),
    RuleItem("zerodha", "contains", "investments", "Zerodha", 210, True),
    RuleItem("groww", "contains", "investments", "Groww", 210, True),
    RuleItem("atm wdl", "contains", "cash", "ATM Withdrawal", 220, True),
    RuleItem("salary", "contains", "income", "Salary", 180, True),
    RuleItem("int.pd", "contains", "income", "Bank Interest", 200, True),
    RuleItem("cashback", "contains", "refund", "Cashback", 190, True),
    RuleItem("refund", "contains", "refund", "Refund", 180, True),
    RuleItem("self transfer", "contains", "transfer", "Self Transfer", 220, True),
]

VALID_CATEGORY_SLUGS = {
    "food", "groceries", "transport", "bills", "shopping", "subscriptions",
    "rent", "health", "education", "entertainment", "travel", "investments",
    "family", "cash", "personal-care", "fees", "income", "refund",
    "transfer", "uncategorized",
}


def _rule_matches(rule: RuleItem, haystack: str, upi_handle: str) -> bool:
    pat = rule.pattern.strip().lower()
    if not pat:
        return False
    if rule.match_type == "upi_handle":
        return bool(upi_handle) and pat in upi_handle.lower()
    if rule.match_type == "regex":
        try:
            return bool(re.search(rule.pattern, haystack, re.IGNORECASE))
        except re.error:
            return False
    return pat in haystack


def _call_gemini_fallback(
    unknown_merchants: Dict[str, str],
    settings: Settings,
) -> Dict[str, Dict[str, Any]]:
    """Classify deduplicated unknown merchant strings via Gemini (privacy-minimized).

    Only sends normalized merchant strings (no UTRs, account numbers, balances, or dates).
    """
    if not settings.ai_enabled or not unknown_merchants:
        return {}

    try:
        from google import genai
    except ImportError:  # pragma: no cover
        logger.warning("google-genai package not installed; skipping Gemini fallback.")
        return {}

    prompt_items = [
        {"key": key, "merchant": label}
        for key, label in list(unknown_merchants.items())[:40]
    ]
    allowed = ", ".join(sorted(VALID_CATEGORY_SLUGS - {"uncategorized"}))
    prompt = (
        "Classify each Indian UPI/bank merchant into exactly one category slug from: "
        f"{allowed}. If truly ambiguous, use 'uncategorized'.\n"
        "Return ONLY a JSON array of objects with fields: "
        "key, category_slug, clean_merchant_name, confidence (0.0 to 1.0).\n\n"
        f"Merchants:\n{json.dumps(prompt_items, ensure_ascii=False)}"
    )

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
        )
        raw_text = (getattr(response, "text", "") or "").strip()
        # Strip optional markdown code fences
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
        parsed = json.loads(raw_text)
        out: Dict[str, Dict[str, Any]] = {}
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                k = str(item.get("key") or "").strip()
                slug = str(item.get("category_slug") or "uncategorized").strip().lower()
                if slug not in VALID_CATEGORY_SLUGS:
                    slug = "uncategorized"
                conf = float(item.get("confidence") or 0.7)
                conf = max(0.0, min(1.0, conf))
                name = str(item.get("clean_merchant_name") or "").strip() or unknown_merchants.get(k, "Unknown")
                if k:
                    out[k] = {
                        "category_slug": slug,
                        "clean_merchant_name": name,
                        "confidence": conf,
                    }
        return out
    except Exception as exc:  # pragma: no cover - external API call
        logger.warning("Gemini categorization fallback failed: %s", exc)
        return {}


def categorize_transactions(
    transactions: List[Dict[str, Any]],
    rules: Optional[List[RuleItem]] = None,
    ai_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    settings: Optional[Settings] = None,
    allow_ai: bool = True,
) -> tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Categorize a batch of transaction dicts in place.

    Returns (transactions, new_ai_cache_entries).
    """
    active_rules = list(rules) if rules is not None else list(BUILTIN_SYSTEM_RULES)
    # Sort: user rules before system rules, then priority descending, then longer pattern first
    active_rules.sort(key=lambda r: (0 if not r.is_system else 1, -r.priority, -len(r.pattern)))
    cache = ai_cache or {}

    unknown_for_ai: Dict[str, str] = {}

    for tx in transactions:
        if tx.get("categorization_source") == "user_override":
            continue

        haystack = " ".join(
            [
                str(tx.get("description_raw") or ""),
                str(tx.get("merchant_normalized") or ""),
                str(tx.get("upi_handle") or ""),
            ]
        ).lower()
        upi_handle = str(tx.get("upi_handle") or "").lower()
        merchant_key = str(tx.get("merchant_key") or tx.get("merchant_normalized") or "").lower().strip()

        matched: Optional[RuleItem] = None
        for rule in active_rules:
            if _rule_matches(rule, haystack, upi_handle):
                matched = rule
                break

        if matched is not None:
            tx["category_slug"] = matched.category_slug
            tx["categorization_source"] = "system_rule" if matched.is_system else "user_rule"
            tx["confidence"] = 0.92 if not matched.is_system else 0.88
            if matched.clean_merchant_name:
                tx["merchant_normalized"] = matched.clean_merchant_name
            continue

        # Check credit heuristic before hitting AI
        if tx.get("direction") == "credit" and re.search(r"\b(salary|payroll|interest)\b", haystack):
            tx["category_slug"] = "income"
            tx["categorization_source"] = "system_rule"
            tx["confidence"] = 0.8
            continue

        # Check AI cache
        cached = cache.get(merchant_key)
        if cached and cached.get("category_slug") in VALID_CATEGORY_SLUGS:
            tx["category_slug"] = cached["category_slug"]
            tx["categorization_source"] = "ai_cache"
            tx["confidence"] = float(cached.get("confidence") or 0.72)
            if cached.get("clean_merchant_name"):
                tx["merchant_normalized"] = cached["clean_merchant_name"]
            continue

        tx["category_slug"] = "uncategorized"
        tx["categorization_source"] = "default"
        tx["confidence"] = 0.0
        if merchant_key and merchant_key != "unknown":
            unknown_for_ai[merchant_key] = str(tx.get("merchant_normalized") or merchant_key)

    new_cache_entries: Dict[str, Dict[str, Any]] = {}
    if allow_ai and settings and settings.ai_enabled and unknown_for_ai:
        ai_results = _call_gemini_fallback(unknown_for_ai, settings)
        for key, res in ai_results.items():
            if res.get("category_slug") and res["category_slug"] != "uncategorized":
                new_cache_entries[key] = res
        for tx in transactions:
            if tx.get("categorization_source") != "default":
                continue
            m_key = str(tx.get("merchant_key") or tx.get("merchant_normalized") or "").lower().strip()
            if m_key in ai_results:
                res = ai_results[m_key]
                tx["category_slug"] = res["category_slug"]
                tx["categorization_source"] = "ai"
                tx["confidence"] = res["confidence"]
                if res.get("clean_merchant_name"):
                    tx["merchant_normalized"] = res["clean_merchant_name"]

    return transactions, new_cache_entries
