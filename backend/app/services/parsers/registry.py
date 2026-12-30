"""Parser registry dispatching CSV, Excel, and PDF uploads + UPI normalization."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from app.services.dedup import assign_fingerprints
from app.services.parsers.base import ParseResult, StatementParseError
from app.services.parsers.csv_excel_parser import parse_csv_or_excel
from app.services.parsers.pdf_parser import parse_pdf
from app.services.upi_normalizer import normalize_narration

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".pdf"}


def parse_statement(
    filename: str,
    content: bytes,
    institution_hint: Optional[str] = None,
    column_mapping: Optional[Dict[str, int]] = None,
) -> ParseResult:
    """Detect file type, parse transactions, normalize UPI narrations, and fingerprint."""
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise StatementParseError(
            f"Unsupported file type '{ext}'. Upload a CSV, XLSX, XLS, or digital PDF statement.",
            code="unsupported_format",
        )
    if not content:
        raise StatementParseError("The uploaded file is empty.", code="empty_file")

    file_type = ext.lstrip(".")
    if file_type == "pdf":
        result = parse_pdf(content, institution_hint=institution_hint)
    else:
        result = parse_csv_or_excel(
            content,
            file_type=file_type,
            institution_hint=institution_hint,
            column_mapping=column_mapping,
        )

    # Normalize every transaction's UPI narration & compute deterministic fingerprints
    for tx in result.transactions:
        norm = normalize_narration(tx.description_raw, existing_ref=tx.reference_no)
        tx.merchant_normalized = norm.merchant_normalized
        tx.merchant_key = norm.merchant_key
        tx.upi_handle = norm.upi_handle
        tx.reference_no = norm.reference_no
        tx.tx_time = norm.tx_time

    assign_fingerprints(result.transactions)
    return result
