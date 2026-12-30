"""Normalize Indian UPI and bank statement narrations.

Extracts:
  - merchant_normalized (clean display name)
  - upi_handle (e.g., swiggy@axisbank)
  - reference_no (UTR / 12-digit UPI ref / cheque ref)
  - merchant_key (lowercase normalized key for deduplication & caching)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

UPI_HANDLE_RE = re.compile(r"\b([a-zA-Z0-9._]{2,}@[a-zA-Z]{2,})\b")
UTR_RE = re.compile(r"\b(?:UTR|UPI\s+Transaction\s+ID|Ref(?:\.?\s*No\.?)?)[:\s-]*([A-Za-z0-9]{8,22})\b", re.IGNORECASE)
TWELVE_DIGIT_RE = re.compile(r"\b(\d{12})\b")
TIME_RE = re.compile(r"\b(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?)\b", re.IGNORECASE)

NOISE_TOKENS = {
    "upi", "dr", "cr", "neft", "imps", "rtgs", "ach", "pos", "pay", "payment",
    "paid to", "received from", "sent to", "transfer to", "from", "to",
    "sbi", "sbin", "hdfc", "icic", "icici", "utib", "axis", "kkbk", "cnrb",
    "barb", "pnb", "yesb", "indb", "fdrl", "ibkl", "idfb", "mahb", "ubin",
    "india", "pvt", "ltd", "private", "limited", "online", "txn", "ref",
}


@dataclass(frozen=True)
class NormalizedNarration:
    merchant_normalized: str
    merchant_key: str
    upi_handle: Optional[str]
    reference_no: Optional[str]
    tx_time: Optional[str]


def _clean_display_name(raw: str) -> str:
    text = re.sub(r"\s+", " ", raw).strip(" -/:._|,;")
    if not text:
        return "Unknown"
    # Strip trailing bank/IFSC suffixes
    text = re.sub(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", "", text).strip(" -/:._|,;")
    text = re.sub(r"\b\d{10,}\b", "", text).strip(" -/:._|,;")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "Unknown"
    if text.isupper() or text.islower():
        return text.title()
    return text


def _make_merchant_key(name: str, upi_handle: Optional[str]) -> str:
    if upi_handle:
        local = upi_handle.split("@", 1)[0].lower()
        local = re.sub(r"[^a-z0-9]+", " ", local).strip()
        if len(local) >= 2:
            return local
    cleaned = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return cleaned or "unknown"


def normalize_narration(
    description_raw: str,
    existing_ref: Optional[str] = None,
) -> NormalizedNarration:
    """Parse noisy Indian bank/UPI narration into structured merchant fields."""
    raw = (description_raw or "").replace("\n", " ").replace("\r", " ")
    raw = re.sub(r"\s+", " ", raw).strip()

    time_match = TIME_RE.search(raw)
    tx_time = time_match.group(1).strip() if time_match else None

    handle_match = UPI_HANDLE_RE.search(raw)
    upi_handle = handle_match.group(1).lower() if handle_match else None

    ref = (existing_ref or "").strip() or None
    if not ref:
        utr_match = UTR_RE.search(raw)
        if utr_match:
            ref = utr_match.group(1)
        else:
            d12 = TWELVE_DIGIT_RE.search(raw)
            if d12:
                ref = d12.group(1)

    merchant = ""

    # Pattern 1: PhonePe / GPay style "Paid to X" / "Received from X"
    pp_match = re.search(
        r"\b(?:paid to|received from|sent to|payment to|transfer to)\s+([^|]+?)(?:\s+(?:utr|upi transaction id|ref)\b|$)",
        raw,
        re.IGNORECASE,
    )
    if pp_match:
        merchant = pp_match.group(1)

    # Pattern 2: HDFC / SBI slash-delimited "UPI/DR/123456789012/SWIGGY/UTIB/swiggy@axisbank/Food"
    elif "/" in raw and raw.upper().startswith("UPI"):
        parts = [p.strip() for p in raw.split("/") if p.strip()]
        candidates = []
        for p in parts:
            pl = p.lower()
            if pl in NOISE_TOKENS:
                continue
            if "@" in p or p.isdigit():
                continue
            if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", p):
                continue
            if len(p) >= 2:
                candidates.append(p)
        if candidates:
            merchant = candidates[0]

    # Pattern 3: Dash-delimited "UPI-ZOMATO-zomato@hdfcbank-630801112301-Order"
    elif "-" in raw and raw.upper().startswith(("UPI-", "NEFT", "IMPS", "POS")):
        parts = [p.strip() for p in raw.split("-") if p.strip()]
        candidates = []
        for p in parts:
            pl = p.lower()
            if pl in NOISE_TOKENS or pl.startswith(("neft", "imps", "upi", "pos")):
                continue
            if "@" in p or re.fullmatch(r"\d{6,}", p) or re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", p):
                continue
            if len(p) >= 2:
                candidates.append(p)
        if candidates:
            # Prefer non-code merchant name
            merchant = candidates[0]

    # Pattern 4: Fallback to raw text minus UTR/UPI tail
    if not merchant:
        stripped = UTR_RE.sub("", raw)
        stripped = UPI_HANDLE_RE.sub("", stripped)
        merchant = stripped

    merchant_clean = _clean_display_name(merchant)
    if merchant_clean == "Unknown" and upi_handle:
        merchant_clean = _clean_display_name(upi_handle.split("@", 1)[0].replace(".", " "))

    merchant_key = _make_merchant_key(merchant_clean, upi_handle)
    return NormalizedNarration(
        merchant_normalized=merchant_clean,
        merchant_key=merchant_key,
        upi_handle=upi_handle,
        reference_no=ref,
        tx_time=tx_time,
    )
