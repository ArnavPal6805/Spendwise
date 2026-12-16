import re

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ...core.cache import invalidate_user
from ...models import Account, Category, CategoryRule, Transaction
from ...schemas import (
    AccountIn,
    AccountOut,
    CategoryIn,
    CategoryOut,
    CategoryUpdate,
    RuleIn,
    RuleOut,
)
from ...services.categorizer import apply_rules
from ..deps import DB, CurrentUser, owned_or_404

router = APIRouter(tags=["categories"])


# ---------- categories ----------
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(user: CurrentUser, db: DB):
    return db.scalars(select(Category).where(Category.user_id == user.id).order_by(Category.kind, Category.name)).all()


@router.get("/categories/usage")
def category_usage(user: CurrentUser, db: DB):
    rows = db.execute(
        select(Transaction.category_id, func.count())
        .where(Transaction.user_id == user.id)
        .group_by(Transaction.category_id)
    ).all()
    rules = db.execute(
        select(CategoryRule.category_id, func.count())
        .where(CategoryRule.user_id == user.id)
        .group_by(CategoryRule.category_id)
    ).all()
    return {"transactions": {str(k): v for k, v in rows}, "rules": {str(k): v for k, v in rules}}


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryIn, user: CurrentUser, db: DB):
    category = Category(user_id=user.id, **payload.model_dump())
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A category with this name already exists.") from None
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, payload: CategoryUpdate, user: CurrentUser, db: DB):
    category = owned_or_404(db, Category, category_id, user, "Category")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A category with this name already exists.") from None
    invalidate_user(user.id)
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, user: CurrentUser, db: DB):
    """Transactions in this category become uncategorised; its rules and budgets are removed."""
    category = owned_or_404(db, Category, category_id, user, "Category")
    for tx in db.scalars(select(Transaction).where(Transaction.category_id == category.id)):
        tx.category_id, tx.categorized_by = None, "none"
    db.delete(category)
    db.commit()
    invalidate_user(user.id)


# ---------- rules ----------
@router.get("/rules", response_model=list[RuleOut])
def list_rules(user: CurrentUser, db: DB):
    return (
        db.scalars(
            select(CategoryRule)
            .where(CategoryRule.user_id == user.id)
            .order_by(CategoryRule.priority, CategoryRule.pattern)
        )
        .unique()
        .all()
    )


@router.post("/rules", status_code=status.HTTP_201_CREATED)
def create_rule(payload: RuleIn, user: CurrentUser, db: DB):
    owned_or_404(db, Category, payload.category_id, user, "Category")
    if payload.match_type == "regex":
        try:
            re.compile(payload.pattern)
        except re.error as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid regular expression: {exc}") from None
    rule = CategoryRule(user_id=user.id, **payload.model_dump(exclude={"apply_to_existing"}))
    db.add(rule)
    db.flush()
    applied = apply_rules(db, user.id, only_uncategorized=True) if payload.apply_to_existing else 0
    db.commit()
    db.refresh(rule)
    invalidate_user(user.id)
    return {"rule": RuleOut.model_validate(rule), "applied": applied}


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, user: CurrentUser, db: DB):
    db.delete(owned_or_404(db, CategoryRule, rule_id, user, "Rule"))
    db.commit()


@router.post("/rules/apply")
def reapply_rules(user: CurrentUser, db: DB, only_uncategorized: bool = True):
    changed = apply_rules(db, user.id, only_uncategorized=only_uncategorized)
    db.commit()
    invalidate_user(user.id)
    return {"changed": changed}


# ---------- accounts ----------
@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(user: CurrentUser, db: DB):
    return db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.name)).all()


@router.post("/accounts", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(payload: AccountIn, user: CurrentUser, db: DB):
    account = Account(user_id=user.id, **payload.model_dump())
    db.add(account)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this name already exists.") from None
    return account
