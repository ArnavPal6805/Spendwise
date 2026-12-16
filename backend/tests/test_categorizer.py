from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.services.categorizer import RuleEngine, fingerprint, normalize_merchant
from app.services.recurring import classify_cadence, detect_recurring


def rule(id, pattern, category_id, kind="expense", match_type="contains", priority=100):
    return SimpleNamespace(
        id=id,
        pattern=pattern,
        category_id=category_id,
        match_type=match_type,
        priority=priority,
        category=SimpleNamespace(kind=kind),
    )


def test_rules_respect_priority_direction_and_word_boundaries():
    engine = RuleEngine(
        [
            rule(1, "amazon", 10),
            rule(2, "amazon prime", 20, priority=5),
            rule(3, "rent", 30),
            rule(4, "refund", 40, kind="income"),
        ],
        fallback_income_id=99,
    )
    assert engine.match("AMAZON PRIME VIDEO", Decimal("299")) == 20  # higher priority wins
    assert engine.match("Amazon order", Decimal("999")) == 10
    assert engine.match("Current account fee", Decimal("50")) is None  # no 'rent' inside 'current'
    assert engine.match("Amazon refund", Decimal("-999")) == 40  # expense rules skip money in
    assert engine.match("Unknown credit", Decimal("-10")) == 99  # income fallback


def test_invalid_regex_rule_is_ignored():
    engine = RuleEngine([rule(1, "([", 1, match_type="regex"), rule(2, "^uber", 2, match_type="regex")])
    assert engine.match("UBER TRIP", Decimal("100")) == 2


def test_merchant_normalisation_strips_noise():
    assert normalize_merchant("UPI/NETFLIX/123456789") == "Netflix"
    assert normalize_merchant("POS 4432 SWIGGY BANGALORE") == "Swiggy Bangalore"
    assert normalize_merchant("123456") == "Unknown"


def test_fingerprint_is_stable_across_whitespace_and_case():
    a = fingerprint(date(2026, 1, 2), "ABC   STORE", Decimal("125"), "Main")
    b = fingerprint(date(2026, 1, 2), "abc store", Decimal("125.00"), "main ")
    assert a == b


def tx(day, amount, merchant="Netflix"):
    return SimpleNamespace(transaction_date=day, amount=Decimal(amount), merchant=merchant, excluded=False)


def test_monthly_subscription_detected_without_brand_list():
    start = date(2026, 1, 5)
    charges = [tx(start + timedelta(days=30 * i), "649", "Obscure Saas Co") for i in range(4)]
    found = detect_recurring(charges)
    assert len(found) == 1
    assert found[0]["cadence"] == "monthly"
    assert found[0]["next_expected"] == charges[-1].transaction_date + timedelta(days=30)


def test_transfers_are_never_subscriptions():
    start = date(2026, 1, 24)
    payments = [tx(start + timedelta(days=30 * i), "12000", "Icici") for i in range(4)]
    for p in payments:
        p.category = SimpleNamespace(kind="transfer")
    assert detect_recurring(payments) == []


def test_irregular_or_variable_charges_are_not_subscriptions():
    irregular = [tx(date(2026, 1, 1) + timedelta(days=d), "100") for d in (0, 3, 40, 41)]
    variable = [tx(date(2026, 1, 1) + timedelta(days=30 * i), str(a)) for i, a in enumerate([100, 400, 90, 700])]
    assert detect_recurring(irregular) == []
    assert detect_recurring(variable) == []


def test_classify_cadence():
    d = date(2026, 1, 1)
    assert classify_cadence([d, d + timedelta(days=7), d + timedelta(days=14)])[0] == "weekly"
    assert classify_cadence([d, d + timedelta(days=365)])[0] == "annual"
    assert classify_cadence([d]) is None
