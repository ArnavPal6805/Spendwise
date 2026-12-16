from datetime import date
from decimal import Decimal

import pytest

from app.schemas import ColumnMapping
from app.services.importer import detect_columns, parse_amount, parse_date, parse_number


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2026-09-01", date(2026, 9, 1)),  # ISO must not be read day-first
        ("01/09/2026", date(2026, 9, 1)),  # bank exports are day-first
        ("1-Sep-2026", date(2026, 9, 1)),
        ("2026-09-01 10:22:00", date(2026, 9, 1)),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["", "not a date"])
def test_parse_date_rejects_bad_values(raw):
    with pytest.raises(ValueError):
        parse_date(raw)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("₹1,234.50", Decimal("1234.50")),
        ("(250.00)", Decimal("-250.00")),
        ("INR 99", Decimal("99")),
        ("500 Cr", Decimal("-500")),
        ("500.00 Dr", Decimal("500.00")),
        ("-", Decimal("0")),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_parse_number_rejects_garbage():
    with pytest.raises(ValueError):
        parse_number("abc")


def test_detect_columns_variants():
    m = detect_columns(["Txn Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Closing Balance"])
    assert (m.date, m.description, m.debit, m.credit, m.amount) == (
        "Txn Date",
        "Narration",
        "Withdrawal Amt",
        "Deposit Amt",
        None,
    )


def test_debit_credit_amounts_are_signed():
    mapping = ColumnMapping(date="d", description="n", debit="Debit", credit="Credit")
    assert parse_amount({"Debit": "100", "Credit": ""}, mapping, []) == Decimal("100")
    assert parse_amount({"Debit": "", "Credit": "40"}, mapping, []) == Decimal("-40")


def test_direction_column_overrides_sign():
    mapping = ColumnMapping(date="d", description="n", amount="Amount")
    assert parse_amount({"Amount": "75", "Type": "CR"}, mapping, ["Type"]) == Decimal("-75")
    assert parse_amount({"Amount": "75", "Type": "DR"}, mapping, ["Type"]) == Decimal("75")
