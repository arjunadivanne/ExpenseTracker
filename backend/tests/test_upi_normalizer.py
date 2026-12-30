"""Tests for Indian UPI & bank narration normalizer."""

from app.services.upi_normalizer import normalize_narration


def test_hdfc_slash_upi():
    res = normalize_narration("UPI/DR/624901112236/SWIGGY/UTIB/swiggy@axisbank/Dinner")
    assert res.merchant_normalized == "Swiggy"
    assert res.upi_handle == "swiggy@axisbank"
    assert res.reference_no == "624901112236"


def test_dash_upi_format():
    res = normalize_narration("UPI-ZOMATO-zomato@hdfcbank-630801112301-Order")
    assert res.merchant_normalized == "Zomato"
    assert res.upi_handle == "zomato@hdfcbank"
    assert res.reference_no == "630801112301"


def test_phonepe_paid_to_format():
    res = normalize_narration("Paid to Apollo Pharmacy UTR: 631900004444")
    assert res.merchant_normalized == "Apollo Pharmacy"
    assert res.reference_no == "631900004444"


def test_gpay_received_from_format():
    res = normalize_narration("Received from Dad UPI Transaction ID: 632644550004")
    assert res.merchant_normalized == "Dad"
    assert res.reference_no == "632644550004"
