"""CSV statement parsing and import.

Two steps: `preview()` detects the columns so the UI can confirm or correct the mapping,
then `import_rows()` validates every row, skips duplicates and stores the rest.
"""

import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Account, ImportBatch, Transaction
from ..schemas import ColumnMapping
from .categorizer import RuleEngine, fingerprint, normalize_merchant


class ImportError_(ValueError):
    """Raised for a file that cannot be imported at all (as opposed to a bad row)."""


HEADER_ALIASES: dict[str, list[str]] = {
    "date": ["date", "transaction date", "txn date", "posted date", "posting date", "value date", "booking date"],
    "description": [
        "description",
        "narration",
        "details",
        "merchant",
        "transaction details",
        "particulars",
        "remarks",
        "name",
        "payee",
    ],
    "amount": ["amount", "transaction amount", "amt", "value", "debit/credit"],
    "debit": ["debit", "withdrawal", "withdrawals", "money out", "debit amount", "withdrawal amt", "dr"],
    "credit": ["credit", "deposit", "deposits", "money in", "credit amount", "deposit amt", "cr"],
    "account": ["account", "account name", "account number", "card"],
}
DIRECTION_HEADERS = ["type", "dr/cr", "transaction type", "cr/dr"]
_CURRENCY_TOKENS = re.compile(r"[₹$€£¥]|INR|USD|EUR|GBP|Rs\.?", re.I)


def _norm(header: object) -> str:
    return re.sub(r"[^a-z0-9/ ]", "", str(header).lower()).strip()


def read_csv(raw: bytes) -> pd.DataFrame:
    try:
        df = pd.read_csv(
            io.BytesIO(raw),
            dtype=str,
            keep_default_na=False,
            sep=None,
            engine="python",
            encoding_errors="replace",
            skip_blank_lines=True,
        )
    except Exception as exc:  # noqa: BLE001 - pandas raises many types
        raise ImportError_(f"Could not read CSV: {exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise ImportError_("The CSV has no transaction rows.")
    return df


def detect_columns(columns: list[str]) -> ColumnMapping:
    """Exact header matches are claimed first for every role, then fuzzy (substring) matches."""
    normalized = {_norm(c): c for c in columns}
    found: dict[str, str | None] = dict.fromkeys(HEADER_ALIASES)
    used: set[str] = set()
    for role, aliases in HEADER_ALIASES.items():
        match = next((normalized[a] for a in aliases if a in normalized and normalized[a] not in used), None)
        if match:
            found[role] = match
            used.add(match)
    for role, aliases in HEADER_ALIASES.items():
        if found[role]:
            continue
        match = next(
            (
                orig
                for norm, orig in normalized.items()
                if orig not in used and any(len(a) > 2 and a in norm for a in aliases)
            ),
            None,
        )
        if match:
            found[role] = match
            used.add(match)
    fuzzy_amount = found["amount"] and _norm(found["amount"]) not in HEADER_ALIASES["amount"]
    if found["debit"] and found["credit"] and fuzzy_amount:
        found["amount"] = None  # a fuzzy "amount" guess loses to an explicit debit/credit pair
    return ColumnMapping(**found)


def preview(raw: bytes) -> dict:
    df = read_csv(raw)
    return {
        "columns": list(df.columns),
        "detected": detect_columns(list(df.columns)),
        "sample_rows": df.head(5).to_dict(orient="records"),
        "row_count": len(df),
    }


def parse_date(value: object) -> date:
    text = str(value or "").strip()
    if not text:
        raise ValueError("missing date")
    if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[ T].*)?$", text):  # ISO: year first
        parsed = pd.to_datetime(text, errors="coerce", yearfirst=True, dayfirst=False)
    else:  # bank exports such as 05/10/2026 are day-first
        parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(parsed):
        raise ValueError(f"invalid date '{text}'")
    return parsed.date()


def parse_number(value: object) -> Decimal:
    s = _CURRENCY_TOKENS.sub("", str(value or "")).replace(",", "").replace(" ", "").strip()
    if s.lower() in ("", "nan", "none", "-", "—"):
        return Decimal("0")
    negative = (s.startswith("(") and s.endswith(")")) or s.endswith("-")
    s = s.strip("()-") if negative else s
    trailing_dr = re.search(r"(dr|cr)$", s, re.I)
    if trailing_dr:
        s = s[: trailing_dr.start()]
    try:
        number = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount '{value}'") from exc
    if trailing_dr and trailing_dr.group(1).lower() == "cr":
        number = -abs(number)
    return -number if negative else number


def parse_amount(row: dict, mapping: ColumnMapping, direction_cols: list[str]) -> Decimal:
    """Return a signed amount: positive = money out, negative = money in."""
    if mapping.debit and mapping.credit and not mapping.amount:
        debit, credit = parse_number(row.get(mapping.debit)), parse_number(row.get(mapping.credit))
        return abs(debit) if debit != 0 else -abs(credit)
    if not mapping.amount:
        raise ValueError("no amount column")
    amount = parse_number(row.get(mapping.amount))
    direction = " ".join(str(row.get(c, "")).lower() for c in direction_cols).strip()
    if direction:
        if re.search(r"\b(cr|credit|deposit)\b", direction):
            return -abs(amount)
        if re.search(r"\b(dr|debit|withdrawal)\b", direction):
            return abs(amount)
    return amount


@dataclass
class ImportOutcome:
    batch: ImportBatch | None
    rows_seen: int
    imported: int = 0
    duplicates: int = 0
    zero_amount: int = 0
    errors: list[dict] = field(default_factory=list)
    invalid: int = 0


def _account(db: Session, user_id: int, name: str, cache: dict[str, Account]) -> Account:
    key = name.lower()
    if key not in cache:
        account = db.scalars(select(Account).where(Account.user_id == user_id, Account.name == name)).first()
        if not account:
            account = Account(user_id=user_id, name=name)
            db.add(account)
            db.flush()
        cache[key] = account
    return cache[key]


def import_rows(
    db: Session, user_id: int, raw: bytes, filename: str, default_account: str, mapping: ColumnMapping | None = None
) -> ImportOutcome:
    df = read_csv(raw)
    detected = detect_columns(list(df.columns))
    if mapping:  # explicit choices from the UI win over detection
        detected = detected.model_copy(update={k: v for k, v in mapping.model_dump().items() if v})
    for role in ("date", "amount", "debit", "credit", "description", "account"):
        col = getattr(detected, role)
        if col and col not in df.columns:
            raise ImportError_(f"Column '{col}' (mapped as {role}) is not in the file.")
    if not detected.date or not detected.description or not (detected.amount or (detected.debit and detected.credit)):
        raise ImportError_(
            "Could not identify the required columns: a date, a description, and an amount (or debit + credit). "
            "Detected columns: " + ", ".join(df.columns)
        )
    direction_cols = [c for c in df.columns if _norm(c) in DIRECTION_HEADERS]
    engine = RuleEngine.for_user(db, user_id)
    existing = set(db.scalars(select(Transaction.fingerprint).where(Transaction.user_id == user_id)))
    accounts: dict[str, Account] = {}

    batch = ImportBatch(user_id=user_id, filename=filename[:255], rows_seen=len(df))
    db.add(batch)
    db.flush()
    outcome = ImportOutcome(batch=batch, rows_seen=len(df))

    for idx, row in enumerate(df.to_dict(orient="records")):
        try:
            tx_date = parse_date(row[detected.date])
            description = str(row[detected.description]).strip()
            if not description:
                raise ValueError("missing description")
            amount = parse_amount(row, detected, direction_cols).quantize(Decimal("0.01"))
            if amount == 0:
                outcome.zero_amount += 1
                continue
            account_name = (str(row.get(detected.account, "")).strip() if detected.account else "") or default_account
            fp = fingerprint(tx_date, description, amount, account_name)
            if fp in existing:
                outcome.duplicates += 1
                continue
            existing.add(fp)
            category_id = engine.match(description, amount)
            db.add(
                Transaction(
                    user_id=user_id,
                    account_id=_account(db, user_id, account_name[:120], accounts).id,
                    import_batch_id=batch.id,
                    transaction_date=tx_date,
                    description=description[:500],
                    merchant=normalize_merchant(description),
                    amount=amount,
                    category_id=category_id,
                    categorized_by="rule" if category_id else "none",
                    fingerprint=fp,
                )
            )
            outcome.imported += 1
        except (ValueError, TypeError, KeyError) as exc:
            outcome.invalid += 1
            if len(outcome.errors) < 10:
                outcome.errors.append({"row": idx + 2, "error": str(exc)})

    batch.imported, batch.duplicates, batch.invalid = outcome.imported, outcome.duplicates, outcome.invalid
    if outcome.imported == 0:
        db.delete(batch)
        outcome.batch = None
    db.flush()
    return outcome
