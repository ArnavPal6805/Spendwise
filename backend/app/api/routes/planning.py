"""Budgets, savings goals and subscriptions."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from ...core.cache import invalidate_user
from ...models import Budget, Category, Goal, Subscription
from ...schemas import (
    BudgetCopy,
    BudgetIn,
    BudgetOut,
    GoalContribution,
    GoalIn,
    GoalOut,
    GoalUpdate,
    SubscriptionOut,
    SubscriptionUpdate,
)
from ...services.recurring import sync_subscriptions
from ..deps import DB, CurrentUser, owned_or_404

router = APIRouter()


# ---------- budgets ----------
@router.get("/budgets", response_model=list[BudgetOut], tags=["budgets"])
def list_budgets(user: CurrentUser, db: DB, month: str | None = None):
    q = select(Budget).where(Budget.user_id == user.id)
    if month:
        q = q.where(Budget.month == month)
    return db.scalars(q.order_by(Budget.month.desc())).unique().all()


@router.put("/budgets", response_model=BudgetOut, tags=["budgets"])
def upsert_budget(payload: BudgetIn, user: CurrentUser, db: DB):
    category = owned_or_404(db, Category, payload.category_id, user, "Category")
    if category.kind != "expense":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Budgets can only be set on expense categories.")
    budget = db.scalars(
        select(Budget).where(
            Budget.user_id == user.id, Budget.month == payload.month, Budget.category_id == payload.category_id
        )
    ).first()
    if budget:
        budget.limit_amount = payload.limit_amount
    else:
        budget = Budget(user_id=user.id, **payload.model_dump())
        db.add(budget)
    db.commit()
    db.refresh(budget)
    invalidate_user(user.id)
    return budget


@router.post("/budgets/copy", tags=["budgets"])
def copy_budgets(payload: BudgetCopy, user: CurrentUser, db: DB):
    """Copy last month's budgets into a new month, keeping any that already exist there."""
    source = db.scalars(select(Budget).where(Budget.user_id == user.id, Budget.month == payload.from_month)).all()
    existing = {
        b.category_id
        for b in db.scalars(select(Budget).where(Budget.user_id == user.id, Budget.month == payload.to_month))
    }
    created = 0
    for b in source:
        if b.category_id not in existing:
            db.add(
                Budget(user_id=user.id, category_id=b.category_id, month=payload.to_month, limit_amount=b.limit_amount)
            )
            created += 1
    db.commit()
    invalidate_user(user.id)
    return {"created": created}


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["budgets"])
def delete_budget(budget_id: int, user: CurrentUser, db: DB):
    db.delete(owned_or_404(db, Budget, budget_id, user, "Budget"))
    db.commit()
    invalidate_user(user.id)


# ---------- goals ----------
@router.get("/goals", response_model=list[GoalOut], tags=["goals"])
def list_goals(user: CurrentUser, db: DB):
    return db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.created_at)).all()


@router.post("/goals", response_model=GoalOut, status_code=status.HTTP_201_CREATED, tags=["goals"])
def create_goal(payload: GoalIn, user: CurrentUser, db: DB):
    goal = Goal(user_id=user.id, **payload.model_dump())
    db.add(goal)
    db.commit()
    return goal


@router.patch("/goals/{goal_id}", response_model=GoalOut, tags=["goals"])
def update_goal(goal_id: int, payload: GoalUpdate, user: CurrentUser, db: DB):
    goal = owned_or_404(db, Goal, goal_id, user, "Goal")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)
    db.commit()
    return goal


@router.post("/goals/{goal_id}/contributions", response_model=GoalOut, tags=["goals"])
def contribute(goal_id: int, payload: GoalContribution, user: CurrentUser, db: DB):
    goal = owned_or_404(db, Goal, goal_id, user, "Goal")
    new_total = float(goal.saved_amount) + payload.amount
    if new_total < 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "You cannot withdraw more than has been saved.")
    goal.saved_amount = round(new_total, 2)
    db.commit()
    return goal


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["goals"])
def delete_goal(goal_id: int, user: CurrentUser, db: DB):
    db.delete(owned_or_404(db, Goal, goal_id, user, "Goal"))
    db.commit()


# ---------- subscriptions ----------
@router.get("/subscriptions", response_model=list[SubscriptionOut], tags=["subscriptions"])
def list_subscriptions(user: CurrentUser, db: DB, include_dismissed: bool = False):
    q = select(Subscription).where(Subscription.user_id == user.id)
    if not include_dismissed:
        q = q.where(Subscription.status != "dismissed")
    return db.scalars(q.order_by(Subscription.status, Subscription.next_expected)).all()


@router.post("/subscriptions/rescan", tags=["subscriptions"])
def rescan_subscriptions(user: CurrentUser, db: DB):
    found = sync_subscriptions(db, user.id)
    db.commit()
    invalidate_user(user.id)
    return {"detected": found}


@router.patch("/subscriptions/{sub_id}", response_model=SubscriptionOut, tags=["subscriptions"])
def update_subscription(sub_id: int, payload: SubscriptionUpdate, user: CurrentUser, db: DB):
    sub = owned_or_404(db, Subscription, sub_id, user, "Subscription")
    sub.status = payload.status
    db.commit()
    invalidate_user(user.id)
    return sub
