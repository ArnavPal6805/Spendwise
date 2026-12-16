import csv
import io
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import Select, asc, desc, func, or_, select

from ...core.cache import invalidate_user
from ...models import Account, Category, Transaction
from ...schemas import BulkCategorize, TransactionIn, TransactionOut, TransactionPage, TransactionUpdate
from ...services.categorizer import RuleEngine, fingerprint, normalize_merchant
from ...services.duplicates import flag_duplicate_candidates
from ...services.recurring import sync_subscriptions
from ..deps import DB, CurrentUser, owned_or_404

router = APIRouter(tags=["transactions"])

SORTS = {
    "date": Transaction.transaction_date,
    "amount": Transaction.amount,
    "merchant": Transaction.merchant,
}


def _filtered(
    user_id: int,
    search: str | None,
    category: str | None,
    account_id: int | None,
    start_date: date | None,
    end_date: date | None,
    min_amount: float | None,
    max_amount: float | None,
    kind: str | None,
    duplicates_only: bool,
) -> Select:
    q = select(Transaction).where(Transaction.user_id == user_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.where(
            or_(Transaction.description.ilike(like), Transaction.merchant.ilike(like), Transaction.notes.ilike(like))
        )
    if category == "none":
        q = q.where(Transaction.category_id.is_(None))
    elif category:
        try:
            q = q.where(Transaction.category_id == int(category))
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "category must be an id or 'none'") from None
    if account_id:
        q = q.where(Transaction.account_id == account_id)
    if start_date:
        q = q.where(Transaction.transaction_date >= start_date)
    if end_date:
        q = q.where(Transaction.transaction_date <= end_date)
    # Amount filters apply to the absolute value so "at least 1000" works for income too.
    if min_amount is not None:
        q = q.where(func.abs(Transaction.amount) >= min_amount)
    if max_amount is not None:
        q = q.where(func.abs(Transaction.amount) <= max_amount)
    if kind == "expense":
        q = q.where(Transaction.amount > 0)
    elif kind == "income":
        q = q.where(Transaction.amount < 0)
    if duplicates_only:
        q = q.where(Transaction.is_duplicate_candidate.is_(True))
    return q


@router.get("/transactions", response_model=TransactionPage)
def list_transactions(
    user: CurrentUser,
    db: DB,
    search: str | None = None,
    category: str | None = Query(None, description="Category id, or 'none' for uncategorised"),
    account_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    kind: Literal["expense", "income"] | None = None,
    duplicates_only: bool = False,
    sort: Literal["date", "amount", "merchant"] = "date",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    q = _filtered(
        user.id, search, category, account_id, start_date, end_date, min_amount, max_amount, kind, duplicates_only
    )
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    direction = desc if order == "desc" else asc
    items = (
        db.scalars(
            q.order_by(direction(SORTS[sort]), direction(Transaction.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return TransactionPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/transactions/export.csv")
def export_transactions(
    user: CurrentUser,
    db: DB,
    search: str | None = None,
    category: str | None = None,
    account_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    kind: Literal["expense", "income"] | None = None,
):
    q = _filtered(user.id, search, category, account_id, start_date, end_date, None, None, kind, False)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Date",
            "Description",
            "Merchant",
            "Amount",
            "Currency",
            "Category",
            "Account",
            "Notes",
            "Categorised by",
            "Possible duplicate",
        ]
    )
    for t in db.scalars(q.order_by(Transaction.transaction_date)).unique():
        writer.writerow(
            [
                t.transaction_date.isoformat(),
                t.description,
                t.merchant,
                f"{t.amount:.2f}",
                user.currency,
                t.category.name if t.category else "Uncategorized",
                t.account.name if t.account else "",
                t.notes or "",
                t.categorized_by,
                "yes" if t.is_duplicate_candidate else "no",
            ]
        )
    suffix = f"{start_date or 'all'}_{end_date or 'latest'}"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="spendwise-{suffix}.csv"'},
    )


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(payload: TransactionIn, user: CurrentUser, db: DB):
    if payload.category_id:
        owned_or_404(db, Category, payload.category_id, user, "Category")
    account = owned_or_404(db, Account, payload.account_id, user, "Account") if payload.account_id else None
    amount = Decimal(str(payload.amount)).quantize(Decimal("0.01"))
    fp = fingerprint(payload.transaction_date, payload.description, amount, account.name if account else "manual")
    if db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.fingerprint == fp)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An identical transaction already exists.")
    category_id = payload.category_id or RuleEngine.for_user(db, user.id).match(payload.description, amount)
    tx = Transaction(
        user_id=user.id,
        account_id=account.id if account else None,
        transaction_date=payload.transaction_date,
        description=payload.description.strip(),
        merchant=normalize_merchant(payload.description),
        amount=amount,
        notes=payload.notes,
        category_id=category_id,
        categorized_by="manual" if payload.category_id else ("rule" if category_id else "none"),
        fingerprint=fp,
    )
    db.add(tx)
    db.flush()
    sync_subscriptions(db, user.id)
    db.commit()
    db.refresh(tx)
    invalidate_user(user.id)
    return tx


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
def update_transaction(tx_id: int, payload: TransactionUpdate, user: CurrentUser, db: DB):
    tx = owned_or_404(db, Transaction, tx_id, user, "Transaction")
    data = payload.model_dump(exclude_unset=True)
    if payload.clear_category:
        tx.category_id, tx.categorized_by = None, "manual"
    elif "category_id" in data and data["category_id"] is not None:
        owned_or_404(db, Category, data["category_id"], user, "Category")
        tx.category_id, tx.categorized_by = data["category_id"], "manual"
    for field in ("merchant", "notes", "excluded", "is_duplicate_candidate"):
        if field in data and data[field] is not None:
            setattr(tx, field, data[field])
    db.commit()
    db.refresh(tx)
    invalidate_user(user.id)
    return tx


@router.post("/transactions/bulk-categorize")
def bulk_categorize(payload: BulkCategorize, user: CurrentUser, db: DB):
    if payload.category_id is not None:
        owned_or_404(db, Category, payload.category_id, user, "Category")
    txs = db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.id.in_(payload.ids))).all()
    for tx in txs:
        tx.category_id, tx.categorized_by = payload.category_id, "manual"
    db.commit()
    invalidate_user(user.id)
    return {"updated": len(txs)}


@router.delete("/transactions/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, user: CurrentUser, db: DB):
    db.delete(owned_or_404(db, Transaction, tx_id, user, "Transaction"))
    db.flush()
    flag_duplicate_candidates(db, user.id)
    sync_subscriptions(db, user.id)
    db.commit()
    invalidate_user(user.id)
