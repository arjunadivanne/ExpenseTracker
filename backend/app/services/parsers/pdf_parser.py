"""Digital (text-based) PDF statement parser using pdfplumber.

Supports HDFC, SBI, ICICI, PhonePe, Paytm, Google Pay (GPay), and a generic
table/line fallback. Rejects encrypted and scanned/image-only PDFs cleanly.
"""

from __future__ import annotations

import io
import re
from typing import List, Optional

import pdfplumber

from app.services.parsers.base import (
    ParseResult,
    ParsedTransaction,
    StatementParseError,
    parse_indian_amount,
    parse_indian_date,
)

DATE_TOKEN_RE = re.compile(
    r"^\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})\b"
)
MONEY_TOKEN_RE = re.compile(
    r"([+-]?\s*(?:Rs\.?|INR|₹)?\s*\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?(?:\s*(?:Cr|Dr)\.?)?)",
    re.IGNORECASE,
)


def _detect_pdf_institution(text: str, hint: Optional[str]) -> str:
    if hint and hint != "auto":
        return hint.lower()
    upper = text.upper()
    if "PHONEPE" in upper:
        return "phonepe"
    if "GOOGLE PAY" in upper or "GPAY" in upper or "UPI TRANSACTION ID" in upper:
        return "gpay"
    if "PAYTM" in upper:
        return "paytm"
    if "HDFC BANK" in upper:
        return "hdfc"
    if "STATE BANK OF INDIA" in upper or "SBI" in upper:
        return "sbi"
    if "ICICI BANK" in upper:
        return "icici"
    return "generic_pdf"


def _parse_table_rows(table: List[List[Optional[str]]], transactions: List[ParsedTransaction]) -> None:
    if not table or len(table) < 2:
        return

    # Find header row inside table
    header_idx = None
    date_col = desc_col = debit_col = credit_col = amount_col = type_col = ref_col = bal_col = None

    for idx, row in enumerate(table[:5]):
        norm = [re.sub(r"\s+", " ", str(c or "").lower()).strip() for c in row]
        d_c = next((i for i, h in enumerate(norm) if "date" in h), None)
        desc_c = next((i for i, h in enumerate(norm) if any(k in h for k in ("detail", "narration", "description", "particular", "remark"))), None)
        amt_c = next((i for i, h in enumerate(norm) if "amount" in h and "withdraw" not in h and "deposit" not in h and "debit" not in h and "credit" not in h), None)
        deb_c = next((i for i, h in enumerate(norm) if any(k in h for k in ("debit", "withdraw"))), None)
        cred_c = next((i for i, h in enumerate(norm) if any(k in h for k in ("credit", "deposit"))), None)
        if d_c is not None and (desc_c is not None) and (amt_c is not None or deb_c is not None or cred_c is not None):
            header_idx = idx
            date_col, desc_col, amount_col, debit_col, credit_col = d_c, desc_c, amt_c, deb_c, cred_c
            type_col = next((i for i, h in enumerate(norm) if h in ("type", "dr/cr", "cr/dr") or "txn type" in h), None)
            ref_col = next((i for i, h in enumerate(norm) if any(k in h for k in ("ref", "utr", "cheque"))), None)
            bal_col = next((i for i, h in enumerate(norm) if "balance" in h), None)
            break

    if header_idx is None:
        # Continuation table without repeated header (multi-page PDFs)
        data_rows = table
        date_col, desc_col, amount_col = 0, 1, len(table[0]) - 1
    else:
        data_rows = table[header_idx + 1 :]

    def _cell(row: List[Optional[str]], col: Optional[int]) -> str:
        if col is None or col < 0 or col >= len(row):
            return ""
        return str(row[col] or "").replace("\n", " ").strip()

    for row in data_rows:
        if not row or not any(str(c or "").strip() for c in row):
            continue
        tx_date = parse_indian_date(_cell(row, date_col))
        if tx_date is None:
            # Multi-line wrapped narration
            extra = _cell(row, desc_col)
            if transactions and extra and not parse_indian_amount(_cell(row, amount_col or debit_col))[0]:
                transactions[-1].description_raw = f"{transactions[-1].description_raw} {extra}".strip()
            continue

        desc = re.sub(r"\s+", " ", _cell(row, desc_col)).strip()
        if not desc:
            continue

        amount: Optional[float] = None
        direction: Optional[str] = None

        if debit_col is not None or credit_col is not None:
            d_amt, _ = parse_indian_amount(_cell(row, debit_col))
            c_amt, _ = parse_indian_amount(_cell(row, credit_col))
            if d_amt and d_amt > 0:
                amount, direction = d_amt, "debit"
            elif c_amt and c_amt > 0:
                amount, direction = c_amt, "credit"
        elif amount_col is not None:
            a_amt, hint_dir = parse_indian_amount(_cell(row, amount_col))
            amount, direction = a_amt, hint_dir
            if type_col is not None:
                t_val = _cell(row, type_col).lower()
                if "debit" in t_val or t_val == "dr":
                    direction = "debit"
                elif "credit" in t_val or t_val == "cr":
                    direction = "credit"
            if direction is None:
                direction = "credit" if re.search(r"\b(received from|refund|cashback|salary|credit|cr)\b", desc, re.IGNORECASE) else "debit"

        if not amount or amount <= 0 or direction not in ("debit", "credit"):
            continue

        bal_amt, _ = parse_indian_amount(_cell(row, bal_col))
        ref_raw = _cell(row, ref_col) or None

        transactions.append(
            ParsedTransaction(
                tx_date=tx_date,
                description_raw=desc,
                amount=round(amount, 2),
                direction=direction,
                balance=round(bal_amt, 2) if bal_amt is not None else None,
                reference_no=ref_raw,
            )
        )


def _parse_text_lines_fallback(text: str, transactions: List[ParsedTransaction]) -> None:
    """Line-by-line regex fallback for PDFs without clear table borders."""
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        dm = DATE_TOKEN_RE.match(line)
        if not dm:
            continue
        tx_date = parse_indian_date(dm.group(1))
        if tx_date is None:
            continue
        rest = line[dm.end():].strip()
        # Look for trailing money amount
        amounts = [m for m in MONEY_TOKEN_RE.finditer(rest) if re.search(r"\d+\.\d{2}|\d{2,}", m.group(1))]
        if not amounts:
            continue
        chosen = amounts[-1]
        amt, hint_dir = parse_indian_amount(chosen.group(1))
        if not amt or amt <= 0:
            continue
        desc = rest[: chosen.start()].strip(" -|")
        if not desc:
            continue
        direction = hint_dir
        if direction is None:
            direction = "credit" if re.search(r"\b(received|refund|cashback|salary|credit|cr)\b", rest, re.IGNORECASE) else "debit"
        transactions.append(
            ParsedTransaction(
                tx_date=tx_date,
                description_raw=desc,
                amount=round(amt, 2),
                direction=direction,
            )
        )


def parse_pdf(content: bytes, institution_hint: Optional[str] = None) -> ParseResult:
    """Extract transactions from a digital (text-based) PDF bank/UPI statement."""
    try:
        pdf = pdfplumber.open(io.BytesIO(content))
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypt" in msg:
            raise StatementParseError(
                "This PDF is password-protected. Please upload an unlocked digital PDF or export as CSV/Excel.",
                code="pdf_encrypted",
            ) from exc
        raise StatementParseError(
            f"Could not open PDF file: {exc}",
            code="pdf_error",
        ) from exc

    transactions: List[ParsedTransaction] = []
    full_text_parts: List[str] = []

    with pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            full_text_parts.append(page_text)
            tables = page.extract_tables() or []
            for table in tables:
                _parse_table_rows(table, transactions)

    full_text = "\n".join(full_text_parts).strip()
    if len(full_text) < 25 and not transactions:
        raise StatementParseError(
            "This PDF appears to be scanned or contains no extractable text. "
            "Scanned/OCR PDFs are not supported in v1—please export as CSV/Excel or upload a digital PDF.",
            code="pdf_scanned",
        )

    if not transactions:
        _parse_text_lines_fallback(full_text, transactions)

    institution = _detect_pdf_institution(full_text, institution_hint)
    warnings: List[str] = []
    if not transactions:
        warnings.append(
            "No transactions could be automatically extracted from this PDF. "
            "Try exporting as CSV/Excel from your bank or UPI app."
        )

    return ParseResult(
        source_institution=institution,
        file_type="pdf",
        transactions=transactions,
        warnings=warnings,
    )
