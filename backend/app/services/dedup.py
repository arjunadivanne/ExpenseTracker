"""Scope-aware transaction fingerprinting & internal transfer detection."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date
from typing import Iterable, List, Set

from app.services.parsers.base import ParsedTransaction

SELF_TRANSFER_KEYWORDS = re.compile(
    r"\b(?:self\s*transfer|own\s*account|to\s*self|from\s*self|cc\s*bill\s*pay|credit\s*card\s*bill|internal\s*transfer)\b",
    re.IGNORECASE,
)


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()[:60]


def assign_fingerprints(transactions: List[ParsedTransaction]) -> List[ParsedTransaction]:
    """Assign deterministic SHA-256 fingerprints with intra-day occurrence indexing.

    - If a reference_no (UTR / cheque no) exists, use (date, amount, direction, ref).
    - Otherwise, include an occurrence index for identical (date, amount, direction, merchant)
      so two legitimate Rs.20 chai payments on the same day are BOTH preserved while
      re-uploading the same statement still skips duplicates.
    """
    seen_counts: dict[tuple[str, str, str, str], int] = defaultdict(int)

    for tx in transactions:
        amt_str = f"{tx.amount:.2f}"
        dt_str = tx.tx_date.isoformat()
        ref_clean = re.sub(r"[^a-zA-Z0-9]", "", (tx.reference_no or "")).upper()

        if ref_clean and len(ref_clean) >= 6:
            payload = f"ref|{dt_str}|{amt_str}|{tx.direction}|{ref_clean}"
        else:
            m_key = _norm_key(tx.merchant_key or tx.description_raw)
            bucket = (dt_str, amt_str, tx.direction, m_key)
            occ = seen_counts[bucket]
            seen_counts[bucket] += 1
            payload = f"occ|{dt_str}|{amt_str}|{tx.direction}|{m_key}|{occ}"

        tx.tx_fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    return transactions


def mark_internal_transfers(transactions: List[dict]) -> Set[int]:
    """Detect probable self-transfers inside a list of transaction dicts.

    Matches:
      1. Explicit self-transfer / own-account keywords in narration.
      2. Matching debit + credit pair with exact same amount within ±1 day.
    Returns indices of transactions flagged as internal transfers.
    """
    flagged: Set[int] = set()
    by_amount: dict[float, list[tuple[int, dict]]] = defaultdict(list)

    for idx, tx in enumerate(transactions):
        desc = tx.get("description_raw") or ""
        if SELF_TRANSFER_KEYWORDS.search(desc):
            flagged.add(idx)
        amt = round(float(tx.get("amount") or 0), 2)
        if amt >= 100:
            by_amount[amt].append((idx, tx))

    for _, group in by_amount.items():
        if len(group) < 2:
            continue
        debits = [(i, t) for i, t in group if t.get("direction") == "debit"]
        credits = [(i, t) for i, t in group if t.get("direction") == "credit"]
        used_credits: Set[int] = set()
        for d_idx, d_tx in debits:
            d_date = d_tx.get("tx_date")
            if isinstance(d_date, str):
                d_date = date.fromisoformat(d_date[:10])
            for c_idx, c_tx in credits:
                if c_idx in used_credits:
                    continue
                c_date = c_tx.get("tx_date")
                if isinstance(c_date, str):
                    c_date = date.fromisoformat(c_date[:10])
                if d_date and c_date and abs((d_date - c_date).days) <= 1:
                    # Avoid falsely pairing identical salary/refund coincidences
                    d_key = (d_tx.get("merchant_normalized") or "").lower()
                    c_key = (c_tx.get("merchant_normalized") or "").lower()
                    if d_key and c_key and ("salary" in c_key or "refund" in c_key):
                        continue
                    flagged.add(d_idx)
                    flagged.add(c_idx)
                    used_credits.add(c_idx)
                    break

    return flagged


def count_duplicates(
    fingerprints: Iterable[str],
    existing_fingerprints: Set[str],
) -> tuple[int, Set[str]]:
    """Return (duplicate_count, duplicate_fingerprint_set)."""
    dups: Set[str] = set()
    dup_count = 0
    for fp in fingerprints:
        if fp in existing_fingerprints:
            dup_count += 1
            dups.add(fp)
    return dup_count, dups
