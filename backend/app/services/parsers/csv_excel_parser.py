"""CSV and Excel (.xlsx / .xls) statement parser with preamble header detection."""

from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from app.services.parsers.base import (
    ParseResult,
    ParsedTransaction,
    StatementParseError,
    parse_indian_amount,
    parse_indian_date,
)

DATE_ALIASES = ("txn date", "transaction date", "date", "value date", "value dt", "posting date")
DESC_ALIASES = ("narration", "description", "transaction remarks", "remarks", "particulars", "details", "transaction details")
DEBIT_ALIASES = ("withdrawal amt", "withdrawal amount", "debit", "withdrawal", "dr amount", "paid out", "debit amount")
CREDIT_ALIASES = ("deposit amt", "deposit amount", "credit", "deposit", "cr amount", "paid in", "credit amount")
AMOUNT_ALIASES = ("amount", "transaction amount", "txn amount", "amt")
TYPE_ALIASES = ("type", "dr/cr", "cr/dr", "txn type", "transaction type", "direction")
REF_ALIASES = ("chq./ref.no.", "ref no", "ref.no", "reference", "utr", "cheque", "transaction id")
BAL_ALIASES = ("closing balance", "balance", "running balance", "available balance")


def _norm_header(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\n", " ").strip().lower())


def _match_col(headers: List[str], aliases: tuple[str, ...]) -> Optional[int]:
    # Exact match first
    for idx, h in enumerate(headers):
        if h in aliases:
            return idx
    # Substring match second
    for idx, h in enumerate(headers):
        if any(alias in h for alias in aliases):
            return idx
    return None


def _detect_institution(text_sample: str, hint: Optional[str]) -> str:
    if hint and hint != "auto":
        return hint.lower()
    upper = text_sample.upper()
    if "HDFC" in upper:
        return "hdfc"
    if "ICICI" in upper or "OPTRANSACTIONHISTORY" in upper:
        return "icici"
    if "STATE BANK" in upper or "SBI" in upper or "TXN DATE" in upper:
        return "sbi"
    if "PHONEPE" in upper:
        return "phonepe"
    if "PAYTM" in upper:
        return "paytm"
    if "GOOGLE PAY" in upper or "GPAY" in upper:
        return "gpay"
    return "generic_csv"


def _read_raw_rows(content: bytes, file_type: str) -> List[List[Any]]:
    if file_type == "csv":
        decoded = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                decoded = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise StatementParseError("Could not decode CSV file encoding.", code="encoding_error")
        reader = csv.reader(io.StringIO(decoded))
        return [row for row in reader]

    if file_type in ("xlsx", "xls"):
        engine = "openpyxl" if file_type == "xlsx" else "xlrd"
        try:
            df = pd.read_excel(io.BytesIO(content), header=None, engine=engine)
        except Exception as exc:
            raise StatementParseError(
                f"Could not read Excel file ({file_type}): {exc}",
                code="excel_error",
            ) from exc
        return df.where(pd.notna(df), None).values.tolist()

    raise StatementParseError(f"Unsupported spreadsheet format: {file_type}", code="unsupported_format")


def _find_header_row(rows: List[List[Any]]) -> Optional[int]:
    """Scan first 30 rows for the header row matching date + description/amount."""
    limit = min(len(rows), 30)
    best_idx = None
    best_score = 0
    for idx in range(limit):
        norm = [_norm_header(c) for c in rows[idx]]
        non_empty = [c for c in norm if c]
        if len(non_empty) < 3:
            continue
        score = 0
        if _match_col(norm, DATE_ALIASES) is not None:
            score += 3
        if _match_col(norm, DESC_ALIASES) is not None:
            score += 3
        if _match_col(norm, DEBIT_ALIASES) is not None:
            score += 2
        if _match_col(norm, CREDIT_ALIASES) is not None:
            score += 2
        if _match_col(norm, AMOUNT_ALIASES) is not None:
            score += 2
        if _match_col(norm, BAL_ALIASES) is not None:
            score += 1
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score >= 5 else None


def parse_csv_or_excel(
    content: bytes,
    file_type: str,
    institution_hint: Optional[str] = None,
    column_mapping: Optional[Dict[str, int]] = None,
) -> ParseResult:
    """Parse CSV/XLSX/XLS bank statement bytes into normalized transactions."""
    rows = _read_raw_rows(content, file_type)
    if not rows:
        raise StatementParseError("The uploaded file is empty.", code="empty_file")

    header_idx = _find_header_row(rows)
    # Detect institution strictly from preamble rows ABOVE the transaction table header
    # so merchant UPI handles like @hdfcbank inside data rows never spoof the bank name.
    preamble_end = header_idx if (header_idx is not None and header_idx > 0) else min(len(rows), 3)
    preamble_text = " ".join(
        str(c or "") for row in rows[:preamble_end] for c in row[:6]
    )
    institution = _detect_institution(preamble_text, institution_hint)
    if header_idx is None:
        # Ask frontend for manual column mapping using first non-empty row
        first_non_empty = next((i for i, r in enumerate(rows) if any(str(c or "").strip() for c in r)), 0)
        headers = [str(c or f"Column {i + 1}").strip() for i, c in enumerate(rows[first_non_empty])]
        if column_mapping:
            header_idx = first_non_empty
        else:
            sample_rows = [
                [str(c or "") for c in r]
                for r in rows[first_non_empty + 1 : first_non_empty + 6]
            ]
            return ParseResult(
                source_institution=institution,
                file_type=file_type,
                needs_column_mapping=True,
                detected_columns=headers,
                sample_rows=sample_rows,
                warnings=["Could not auto-detect statement columns. Please map them below."],
            )

    raw_headers = [str(c or f"Column {i + 1}").strip() for i, c in enumerate(rows[header_idx])]
    norm_headers = [_norm_header(h) for h in raw_headers]

    if column_mapping:
        date_col = column_mapping.get("date")
        desc_col = column_mapping.get("description")
        debit_col = column_mapping.get("debit")
        credit_col = column_mapping.get("credit")
        amount_col = column_mapping.get("amount")
        type_col = column_mapping.get("type")
        ref_col = column_mapping.get("reference")
        bal_col = column_mapping.get("balance")
    else:
        date_col = _match_col(norm_headers, DATE_ALIASES)
        desc_col = _match_col(norm_headers, DESC_ALIASES)
        debit_col = _match_col(norm_headers, DEBIT_ALIASES)
        credit_col = _match_col(norm_headers, CREDIT_ALIASES)
        amount_col = _match_col(norm_headers, AMOUNT_ALIASES) if (debit_col is None and credit_col is None) else None
        type_col = _match_col(norm_headers, TYPE_ALIASES)
        ref_col = _match_col(norm_headers, REF_ALIASES)
        bal_col = _match_col(norm_headers, BAL_ALIASES)

    if date_col is None or desc_col is None or (debit_col is None and credit_col is None and amount_col is None):
        sample_rows = [
            [str(c or "") for c in r]
            for r in rows[header_idx + 1 : header_idx + 6]
        ]
        return ParseResult(
            source_institution=institution,
            file_type=file_type,
            needs_column_mapping=True,
            detected_columns=raw_headers,
            sample_rows=sample_rows,
            warnings=["Required columns (Date, Description, Amount/Debit/Credit) were not all detected."],
        )

    def _cell(row: List[Any], col: Optional[int]) -> Any:
        if col is None or col < 0 or col >= len(row):
            return None
        return row[col]

    transactions: List[ParsedTransaction] = []
    skipped = 0

    for row in rows[header_idx + 1 :]:
        if not row or not any(str(c or "").strip() for c in row):
            continue

        tx_date = parse_indian_date(_cell(row, date_col))
        if tx_date is None:
            # Handle wrapped multi-line narration attached to previous transaction
            extra_desc = str(_cell(row, desc_col) or "").strip()
            if transactions and extra_desc and not any(
                parse_indian_amount(_cell(row, c))[0]
                for c in (debit_col, credit_col, amount_col)
                if c is not None
            ):
                if extra_desc.lower() not in {"closing balance", "total", "statement summary"}:
                    transactions[-1].description_raw = f"{transactions[-1].description_raw} {extra_desc}".strip()
            else:
                skipped += 1
            continue

        desc = re.sub(r"\s+", " ", str(_cell(row, desc_col) or "")).strip()
        if not desc:
            skipped += 1
            continue

        amount: Optional[float] = None
        direction: Optional[str] = None

        if debit_col is not None or credit_col is not None:
            d_amt, _ = parse_indian_amount(_cell(row, debit_col))
            c_amt, _ = parse_indian_amount(_cell(row, credit_col))
            if d_amt and d_amt > 0:
                amount = d_amt
                direction = "debit"
            elif c_amt and c_amt > 0:
                amount = c_amt
                direction = "credit"
        elif amount_col is not None:
            a_amt, hint_dir = parse_indian_amount(_cell(row, amount_col))
            amount = a_amt
            direction = hint_dir
            if type_col is not None:
                t_val = str(_cell(row, type_col) or "").strip().lower()
                if t_val in {"dr", "debit", "d", "withdrawal", "paid"}:
                    direction = "debit"
                elif t_val in {"cr", "credit", "c", "deposit", "received"}:
                    direction = "credit"
            if direction is None:
                direction = "credit" if re.search(r"\b(received|refund|cashback|salary|credit|cr)\b", desc, re.IGNORECASE) else "debit"

        if not amount or amount <= 0 or direction not in ("debit", "credit"):
            skipped += 1
            continue

        bal_amt, _ = parse_indian_amount(_cell(row, bal_col))
        ref_raw = str(_cell(row, ref_col) or "").strip() or None
        if ref_raw and ref_raw.lower() in {"nan", "none", "-"}:
            ref_raw = None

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

    warnings: List[str] = []
    if skipped:
        warnings.append(f"Skipped {skipped} non-transaction/summary row(s).")

    return ParseResult(
        source_institution=institution,
        file_type=file_type,
        transactions=transactions,
        detected_columns=raw_headers,
        warnings=warnings,
    )
