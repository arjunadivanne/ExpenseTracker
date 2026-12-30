"""Tests for dedup, categorizer priority, anomaly detector, and forecaster."""

from datetime import date

from app.config import Settings
from app.services.anomaly_detector import detect_anomalies
from app.services.categorizer import RuleItem, categorize_transactions
from app.services.dedup import mark_internal_transfers
from app.services.forecaster import compute_forecast


def test_internal_transfer_matching():
    txs = [
        {"tx_date": "2026-11-05", "amount": 15000.0, "direction": "debit", "description_raw": "IMPS to own savings", "merchant_normalized": "Own Savings"},
        {"tx_date": "2026-11-05", "amount": 15000.0, "direction": "credit", "description_raw": "IMPS from HDFC", "merchant_normalized": "HDFC"},
        {"tx_date": "2026-11-06", "amount": 450.0, "direction": "debit", "description_raw": "Swiggy order", "merchant_normalized": "Swiggy"},
    ]
    flagged = mark_internal_transfers(txs)
    assert 0 in flagged and 1 in flagged
    assert 2 not in flagged


def test_categorizer_priority_and_offline_mode():
    txs = [
        {"description_raw": "UPI/SWIGGY INSTAMART", "merchant_normalized": "Swiggy", "upi_handle": "instamart@axis", "direction": "debit", "merchant_key": "instamart"},
        {"description_raw": "UPI/K V RAJU", "merchant_normalized": "K V Raju", "upi_handle": "kvraju@okaxis", "direction": "debit", "merchant_key": "kvraju"},
        {"description_raw": "Already set", "merchant_normalized": "Custom", "direction": "debit", "categorization_source": "user_override", "category_slug": "family"},
    ]
    user_rules = [
        RuleItem("kvraju@okaxis", "upi_handle", "groceries", "Raju Veg Store", 300, False),
        RuleItem("swiggy instamart", "contains", "groceries", "Swiggy Instamart", 220, True),
    ]
    settings = Settings(gemini_api_key="")
    categorize_transactions(txs, rules=user_rules, settings=settings, allow_ai=True)
    assert txs[0]["category_slug"] == "groceries"
    assert txs[1]["category_slug"] == "groceries"
    assert txs[1]["categorization_source"] == "user_rule"
    assert txs[1]["merchant_normalized"] == "Raju Veg Store"
    assert txs[2]["category_slug"] == "family"
    assert txs[2]["categorization_source"] == "user_override"


def test_anomaly_detector_signals():
    txs = [
        # Normal food spends
        {"tx_date": "2026-09-05", "merchant_normalized": "Swiggy", "category_slug": "food", "category_name": "Food", "amount": 400.0, "direction": "debit"},
        {"tx_date": "2026-09-12", "merchant_normalized": "Zomato", "category_slug": "food", "category_name": "Food", "amount": 450.0, "direction": "debit"},
        {"tx_date": "2026-10-05", "merchant_normalized": "Swiggy", "category_slug": "food", "category_name": "Food", "amount": 420.0, "direction": "debit"},
        {"tx_date": "2026-10-12", "merchant_normalized": "Zomato", "category_slug": "food", "category_name": "Food", "amount": 380.0, "direction": "debit"},
        # Spike in food
        {"tx_date": "2026-11-08", "merchant_normalized": "Swiggy", "category_slug": "food", "category_name": "Food", "amount": 4850.0, "direction": "debit"},
        # Possible duplicate
        {"tx_date": "2026-11-03", "merchant_normalized": "Netflix", "category_slug": "subscriptions", "category_name": "Subscriptions", "amount": 649.0, "direction": "debit"},
        {"tx_date": "2026-11-03", "merchant_normalized": "Netflix", "category_slug": "subscriptions", "category_name": "Subscriptions", "amount": 649.0, "direction": "debit"},
        # Recurring subscription jump
        {"tx_date": "2026-09-05", "merchant_normalized": "Airtel", "category_slug": "bills", "category_name": "Bills", "amount": 799.0, "direction": "debit"},
        {"tx_date": "2026-10-05", "merchant_normalized": "Airtel", "category_slug": "bills", "category_name": "Bills", "amount": 799.0, "direction": "debit"},
        {"tx_date": "2026-11-05", "merchant_normalized": "Airtel", "category_slug": "bills", "category_name": "Bills", "amount": 999.0, "direction": "debit"},
        # New large merchant
        {"tx_date": "2026-11-14", "merchant_normalized": "Sharma Electronics", "category_slug": "shopping", "category_name": "Shopping", "amount": 14999.0, "direction": "debit"},
    ]
    detect_anomalies(txs)
    assert txs[4]["is_anomaly"] is True  # Swiggy spike
    assert txs[6]["is_anomaly"] is True and txs[6]["anomaly_kind"] == "possible_duplicate"
    assert txs[9]["is_anomaly"] is True and txs[9]["anomaly_kind"] == "subscription_jump"
    assert txs[10]["is_anomaly"] is True  # New large merchant / global outlier


def test_forecaster_confidence_levels_and_anomaly_exclusion():
    one_month = [
        {"tx_date": "2026-11-02", "merchant_normalized": "Rent", "category_slug": "rent", "amount": 20000.0, "direction": "debit"},
        {"tx_date": "2026-11-10", "merchant_normalized": "Swiggy", "category_slug": "food", "amount": 2000.0, "direction": "debit"},
    ]
    fc1 = compute_forecast(one_month, target_month=date(2026, 12, 1))
    assert fc1["confidence_level"] == "low"
    assert fc1["predicted_total"] > 0

    three_months = [
        {"tx_date": "2026-09-02", "merchant_normalized": "Rent", "category_slug": "rent", "amount": 20000.0, "direction": "debit"},
        {"tx_date": "2026-09-10", "merchant_normalized": "Swiggy", "category_slug": "food", "amount": 1000.0, "direction": "debit"},
        {"tx_date": "2026-10-02", "merchant_normalized": "Rent", "category_slug": "rent", "amount": 20000.0, "direction": "debit"},
        {"tx_date": "2026-10-10", "merchant_normalized": "Swiggy", "category_slug": "food", "amount": 1200.0, "direction": "debit"},
        {"tx_date": "2026-11-02", "merchant_normalized": "Rent", "category_slug": "rent", "amount": 20000.0, "direction": "debit"},
        {"tx_date": "2026-11-10", "merchant_normalized": "Swiggy", "category_slug": "food", "amount": 1100.0, "direction": "debit"},
        {"tx_date": "2026-11-14", "merchant_normalized": "Big TV", "category_slug": "shopping", "amount": 30000.0, "direction": "debit", "is_anomaly": True, "user_dismissed_anomaly": False},
    ]
    fc_excl = compute_forecast(three_months, exclude_anomalies=True, target_month=date(2026, 12, 1))
    fc_incl = compute_forecast(three_months, exclude_anomalies=False, target_month=date(2026, 12, 1))
    assert fc_excl["confidence_level"] == "high"
    recurring_merchants = {r["merchant"] for r in fc_excl["recurring_items"]}
    assert "Rent" in recurring_merchants
    assert fc_excl["recurring_total"] == 21100.0  # Rent (20,000) + consistent monthly Swiggy (1,100)
    assert fc_incl["predicted_total"] > fc_excl["predicted_total"]
    assert fc_excl["predicted_low"] <= fc_excl["predicted_total"] <= fc_excl["predicted_high"]
