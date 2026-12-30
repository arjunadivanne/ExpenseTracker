"""Tests for CSV, Excel, and digital PDF parsers + error handling."""

from pathlib import Path

import pytest

from app.services.parsers.base import StatementParseError
from app.services.parsers.registry import parse_statement

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


def test_parse_hdfc_csv_with_preamble():
    p = SAMPLES_DIR / "hdfc_bank_sample.csv"
    if not p.exists():
        pytest.skip("Run scripts/generate_samples.py first")
    res = parse_statement(p.name, p.read_bytes())
    assert res.source_institution == "hdfc"
    assert not res.needs_column_mapping
    assert len(res.transactions) >= 30
    assert any(t.direction == "credit" and t.amount == 85000.0 for t in res.transactions)
    assert any(t.merchant_normalized == "Swiggy" and t.amount == 4850.0 for t in res.transactions)


def test_parse_sbi_csv_preserves_same_day_identical_small_payments():
    p = SAMPLES_DIR / "sbi_bank_sample.csv"
    if not p.exists():
        pytest.skip("Run scripts/generate_samples.py first")
    res = parse_statement(p.name, p.read_bytes())
    chai_20 = [t for t in res.transactions if t.amount == 20.0]
    assert len(chai_20) == 3
    fps = {t.tx_fingerprint for t in chai_20}
    assert len(fps) == 3  # occurrence index keeps all 3 distinct!


def test_parse_icici_xlsx():
    p = SAMPLES_DIR / "icici_bank_sample.xlsx"
    if not p.exists():
        pytest.skip("Run scripts/generate_samples.py first")
    res = parse_statement(p.name, p.read_bytes())
    assert res.source_institution == "icici"
    assert len(res.transactions) == 5


def test_parse_phonepe_pdf():
    p = SAMPLES_DIR / "phonepe_sample.pdf"
    if not p.exists():
        pytest.skip("Run scripts/generate_samples.py first")
    res = parse_statement(p.name, p.read_bytes())
    assert res.source_institution == "phonepe"
    assert len(res.transactions) == 6
    assert any(t.direction == "credit" and t.amount == 1200.0 for t in res.transactions)


def test_parse_gpay_pdf():
    p = SAMPLES_DIR / "gpay_sample.pdf"
    if not p.exists():
        pytest.skip("Run scripts/generate_samples.py first")
    res = parse_statement(p.name, p.read_bytes())
    assert res.source_institution == "gpay"
    assert len(res.transactions) == 4


def test_unknown_csv_requests_column_mapping():
    raw = b"ColA,ColB,ColC\nfoo,bar,baz\n1,2,3\n"
    res = parse_statement("mystery.csv", raw)
    assert res.needs_column_mapping is True
    assert res.detected_columns == ["ColA", "ColB", "ColC"]


def test_unsupported_extension_raises():
    with pytest.raises(StatementParseError) as exc:
        parse_statement("notes.txt", b"hello world")
    assert exc.value.code == "unsupported_format"
