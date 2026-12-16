"""Turn a bank statement PDF into CSV rows the regular importer understands.

Bank PDFs are table-based: we extract every table on every page, find the header row
(the first row in which a date, description and amount/debit+credit column are detected),
then keep every later row with the same number of columns. Repeated headers on later pages
are skipped, and multi-line cells are joined. Scanned (image-only) PDFs have no text
layer and are rejected with a clear message.
"""

import csv
import io
import logging

import pdfplumber

from .importer import ImportError_, detect_columns

log = logging.getLogger(__name__)
MAX_PAGES = 300


def _clean(cell: object) -> str:
    return " ".join(str(cell or "").split())


def _open(raw: bytes, password: str | None):
    try:
        return pdfplumber.open(io.BytesIO(raw), password=password or "")
    except Exception as exc:  # noqa: BLE001 - pdfminer wraps errors in several types
        if "password" in repr(exc).lower():
            raise ImportError_(
                "This PDF is password-protected. Enter its password (banks often use your date of birth or "
                "customer ID)."
                if not password
                else "The PDF password is incorrect."
            ) from None
        raise ImportError_("This file could not be read as a PDF.") from None


def extract_rows(raw: bytes, password: str | None = None) -> list[list[str]]:
    with _open(raw, password) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ImportError_(f"PDF has more than {MAX_PAGES} pages; split it or export a CSV.")
        tables: list[list[list[str]]] = []
        has_text = False
        for page in pdf.pages:
            has_text = has_text or bool((page.extract_text() or "").strip())
            for table in page.extract_tables():
                tables.append([[_clean(c) for c in row] for row in table if row])

    header: list[str] | None = None
    rows: list[list[str]] = []
    for table in tables:
        for row in table:
            if header is None:
                if sum(bool(c) for c in row) < 3:
                    continue
                m = detect_columns(row)
                if m.date and m.description and (m.amount or (m.debit and m.credit)):
                    header = row
                continue
            if row == header or len(row) != len(header) or not any(row):
                continue
            rows.append(row)

    if header is None:
        if not has_text:
            raise ImportError_("This PDF looks scanned (no text layer), so it can't be read. Export a CSV instead.")
        raise ImportError_("Couldn't find a transactions table in this PDF. Export the statement as CSV instead.")
    if not rows:
        raise ImportError_("Found the statement table but no transaction rows in it.")
    # Blank header cells still need names so columns can be mapped.
    named = [h or f"Column {i + 1}" for i, h in enumerate(header)]
    return [named, *rows]


def pdf_to_csv(raw: bytes, password: str | None = None) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(extract_rows(raw, password))
    return out.getvalue().encode()
