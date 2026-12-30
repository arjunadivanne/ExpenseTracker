"""Shared parser models, Indian date/amount helpers, and error types."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d %b %Y",
    "%d %B %Y",
    "%d %b, %Y",
    "%d %B, %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d-%b-%Y",
    "%d-%b-%y",
)


class StatementParseError(Exception):
    """Raised when a statement cannot be parsed (encrypted, scanned, malformed)."""

    def __init__(self, message: str, code: str = "parse_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class ParsedTransaction:
    tx_date: date
    description_raw: str
    amount: float  # always positive
    direction: str  # "debit" | "credit"
    balance: Optional[float] = None
    reference_no: Optional[str] = None
    tx_time: Optional[str] = None
    merchant_normalized: str = "Unknown"
    merchant_key: str = "unknown"
    upi_handle: Optional[str] = None
    tx_fingerprint: str = ""
    category_slug: str = "uncategorized"
    categorization_source: str = "default"
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tx_date": self.tx_date.isoformat(),
            "tx_time": self.tx_time,
            "description_raw": self.description_raw,
            "merchant_normalized": self.merchant_normalized,
            "merchant_key": self.merchant_key,
            "upi_handle": self.upi_handle,
            "reference_no": self.reference_no,
            "amount": round(self.amount, 2),
            "direction": self.direction,
            "balance": round(self.balance, 2) if self.balance is not None else None,
            "tx_fingerprint": self.tx_fingerprint,
            "category_slug": self.category_slug,
            "categorization_source": self.categorization_source,
            "confidence": round(self.confidence, 2),
        }


@dataclass
class ParseResult:
    source_institution: str
    file_type: str
    transactions: List[ParsedTransaction] = field(default_factory=list)
    needs_column_mapping: bool = False
    detected_columns: List[str] = field(default_factory=list)
    sample_rows: List[List[str]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def parse_indian_date(value: Any) -> Optional[date]:
    """Parse common Indian bank/UPI date strings (or Excel/pandas date objects)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = str(value).replace("\n", " ").strip()
    if not text or text.lower() in {"nan", "none", "nat", "-"}:
        return None

    # Strip trailing time if present like "05 Nov, 2026 08:15 PM"
    text_no_time = re.sub(r"\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?$", "", text, flags=re.IGNORECASE).strip()
    # Strip trailing comma
    text_no_time = text_no_time.strip(", ")

    for candidate in (text_no_time, text):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue

    # Try regex extraction of DD/MM/YYYY inside noisy string
    m = re.search(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", text)
    if m:
        raw_d = m.group(1)
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
            try:
                return datetime.strptime(raw_d, fmt).date()
            except ValueError:
                continue
    return None


def parse_indian_amount(value: Any) -> tuple[Optional[float], Optional[str]]:
    """Parse Indian formatted currency values into (positive_float, direction_hint).

    direction_hint is 'debit', 'credit', or None if not indicated.
    """
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        import math
        if math.isnan(value):
            return None, None
        f = float(value)
        if f < 0:
            return abs(f), "debit"
        return abs(f), None

    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "-", "--", "nil"}:
        return None, None

    direction_hint: Optional[str] = None
    upper = text.upper()
    if re.search(r"\bDR\.?\b", upper) or text.startswith("-") or (text.startswith("(") and text.endswith(")")):
        direction_hint = "debit"
    elif re.search(r"\bCR\.?\b", upper) or text.startswith("+"):
        direction_hint = "credit"

    cleaned = re.sub(r"(?:RS\.?|INR|₹|CR\.?|DR\.?|\s|,|\(|\)|\+)", "", text, flags=re.IGNORECASE)
    cleaned = cleaned.replace("-", "").strip()
    if not cleaned:
        return None, direction_hint
    try:
        return abs(float(cleaned)), direction_hint
    except ValueError:
        return None, direction_hint
