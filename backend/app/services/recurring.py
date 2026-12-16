"""Recurring-charge (subscription) detection.

Rather than a hardcoded list of brand names, any merchant whose charges have both a
regular cadence and a stable amount is treated as recurring:

* at least 3 charges (2 for annual cadences),
* the median gap between charges falls in a known cadence window,
* most gaps are close to that median,
* amounts vary by less than 20% from the median amount.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Subscription, Transaction
from .categorizer import merchant_key

CADENCES: list[tuple[str, int, int, int]] = [
    # name, min gap, max gap, nominal days
    ("weekly", 5, 9, 7),
    ("monthly", 25, 35, 30),
    ("quarterly", 80, 100, 91),
    ("annual", 340, 390, 365),
]


def classify_cadence(dates: list[date]) -> tuple[str, int] | None:
    gaps = [(b - a).days for a, b in zip(dates, dates[1:], strict=False) if (b - a).days > 0]
    if not gaps:
        return None
    mid = median(gaps)
    for name, low, high, nominal in CADENCES:
        if low <= mid <= high:
            regular = sum(low <= g <= high for g in gaps)
            if regular / len(gaps) >= 0.6:
                return name, nominal
    return None


def detect_recurring(transactions: list[Transaction]) -> list[dict]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for tx in transactions:
        category = getattr(tx, "category", None)
        if tx.amount > 0 and not tx.excluded and not (category and category.kind == "transfer"):
            groups[merchant_key(tx.merchant)].append(tx)
    found = []
    for key, txs in groups.items():
        if not key:
            continue
        txs.sort(key=lambda t: t.transaction_date)
        dates = [t.transaction_date for t in txs]
        cadence = classify_cadence(dates)
        if not cadence:
            continue
        name, nominal = cadence
        if len(txs) < (2 if name == "annual" else 3):
            continue
        amounts = [Decimal(t.amount) for t in txs]
        typical = Decimal(median(amounts))
        if typical <= 0 or any(abs(a - typical) / typical > Decimal("0.2") for a in amounts[-4:]):
            continue
        last = dates[-1]
        found.append(
            {
                "merchant_key": key,
                "merchant": txs[-1].merchant,
                "typical_amount": typical.quantize(Decimal("0.01")),
                "cadence": name,
                "last_charge": last,
                "next_expected": last + timedelta(days=nominal),
                "occurrence_count": len(txs),
                "nominal_days": nominal,
            }
        )
    return found


def sync_subscriptions(db: Session, user_id: int, today: date | None = None) -> int:
    """Upsert detected subscriptions. Dismissed ones stay dismissed; stale ones become inactive."""
    today = today or date.today()
    txs = db.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.amount > 0)).all()
    existing = {s.merchant_key: s for s in db.scalars(select(Subscription).where(Subscription.user_id == user_id))}
    detected = detect_recurring(list(txs))
    detected_keys = {item["merchant_key"] for item in detected}
    for key, sub in existing.items():  # no longer recurring (e.g. recategorised as a transfer)
        if key not in detected_keys and sub.status != "dismissed":
            db.delete(sub)
    for item in detected:
        stale = today - item["last_charge"] > timedelta(days=int(item["nominal_days"] * 1.6))
        sub = existing.get(item["merchant_key"])
        fields = {k: v for k, v in item.items() if k != "nominal_days"}
        if sub is None:
            sub = Subscription(user_id=user_id, **fields, status="inactive" if stale else "active")
            db.add(sub)
        else:
            for k, v in fields.items():
                setattr(sub, k, v)
            if sub.status != "dismissed":
                sub.status = "inactive" if stale else "active"
    db.flush()
    return len(detected)
