"""Merchant normalisation, de-duplication fingerprints and the rule-based categoriser."""

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Category, CategoryRule, Transaction

_NOISE = re.compile(
    r"\b(UPI|POS|IMPS|NEFT|RTGS|ACH|CARD|DEBIT|CREDIT|TXN|REF|ID|NO|PURCHASE|PAYMENT|TO|FROM|VIA)\b", re.I
)


def normalize_merchant(description: str) -> str:
    text = description.replace("/", " ").replace("*", " ")
    text = _NOISE.sub(" ", text)
    text = re.sub(r"\S+@\S+", " ", text)  # UPI handles / emails
    text = re.sub(r"\d{4,}", " ", text)  # account / reference numbers
    text = re.sub(r"[^A-Za-z0-9 &'.-]", " ", text)
    words = [w for w in text.split() if len(w) > 1 or w == "&"]
    merchant = " ".join(words[:4]).strip(" -.")
    return merchant.title()[:200] if merchant else "Unknown"


def merchant_key(merchant: str) -> str:
    return re.sub(r"[^a-z0-9]", "", merchant.lower())


def fingerprint(tx_date: date, description: str, amount: Decimal, account: str) -> str:
    normalized = re.sub(r"\s+", " ", description.lower()).strip()
    canonical = f"{tx_date.isoformat()}|{normalized}|{Decimal(amount):.2f}|{account.lower().strip()}"
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class CompiledRule:
    category_id: int
    kind: str
    matcher: re.Pattern


class RuleEngine:
    """Applies a user's rules in priority order. Expense categories match only money out,
    income categories only money in, transfers either way."""

    def __init__(self, rules: Iterable[CategoryRule], fallback_income_id: int | None = None):
        compiled: list[tuple[int, int, CompiledRule]] = []
        for rule in rules:
            try:
                if rule.match_type == "regex":
                    pattern = re.compile(rule.pattern, re.I)
                elif rule.match_type == "starts_with":
                    pattern = re.compile(r"^\s*" + re.escape(rule.pattern), re.I)
                else:  # "contains", anchored at a word start so "rent" does not match "current"
                    pattern = re.compile(r"(?<![a-z0-9])" + re.escape(rule.pattern), re.I)
            except re.error:
                continue
            compiled.append((rule.priority, rule.id or 0, CompiledRule(rule.category_id, rule.category.kind, pattern)))
        compiled.sort(key=lambda r: (r[0], r[1]))
        self.rules = [c for _, _, c in compiled]
        self.fallback_income_id = fallback_income_id

    def match(self, description: str, amount: Decimal) -> int | None:
        is_income = Decimal(amount) < 0
        for rule in self.rules:
            if rule.kind == "expense" and is_income:
                continue
            if rule.kind == "income" and not is_income:
                continue
            if rule.matcher.search(description):
                return rule.category_id
        return self.fallback_income_id if is_income else None

    @classmethod
    def for_user(cls, db: Session, user_id: int) -> "RuleEngine":
        rules = db.scalars(select(CategoryRule).where(CategoryRule.user_id == user_id)).all()
        income = db.scalars(
            select(Category).where(Category.user_id == user_id, Category.kind == "income").order_by(Category.id)
        ).first()
        return cls(rules, income.id if income else None)


def apply_rules(db: Session, user_id: int, only_uncategorized: bool = True) -> int:
    """Re-run rules over existing transactions. Manual and AI choices are never overwritten."""
    engine = RuleEngine.for_user(db, user_id)
    q = select(Transaction).where(Transaction.user_id == user_id, Transaction.categorized_by.in_(["none", "rule"]))
    if only_uncategorized:
        q = q.where(Transaction.category_id.is_(None))
    changed = 0
    for tx in db.scalars(q):
        category_id = engine.match(tx.description, tx.amount)
        if category_id and category_id != tx.category_id:
            tx.category_id = category_id
            tx.categorized_by = "rule"
            changed += 1
    db.flush()
    return changed
