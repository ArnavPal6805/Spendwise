"""Flags likely duplicates: same user, date, amount and merchant, but a different description
or account (exact duplicates are already blocked by the fingerprint at import time)."""

from collections import defaultdict

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Transaction
from .categorizer import merchant_key


def flag_duplicate_candidates(db: Session, user_id: int) -> int:
    db.execute(update(Transaction).where(Transaction.user_id == user_id).values(is_duplicate_candidate=False))
    groups: dict[tuple, list[Transaction]] = defaultdict(list)
    for tx in db.scalars(select(Transaction).where(Transaction.user_id == user_id)):
        groups[(tx.transaction_date, tx.amount, merchant_key(tx.merchant))].append(tx)
    flagged = 0
    for txs in groups.values():
        if len(txs) > 1:
            for tx in txs:
                tx.is_duplicate_candidate = True
                flagged += 1
    db.flush()
    return flagged
