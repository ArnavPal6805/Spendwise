"""Analytics, notifications and the optional AI endpoints."""

from datetime import date

from fastapi import APIRouter, HTTPException, Query, status

from ...core.cache import cached, invalidate_user
from ...core.config import get_settings
from ...schemas import AICategorizeOut, AskIn, AskOut
from ...services import ai, analytics
from ..deps import DB, CurrentUser

router = APIRouter()

MONTH = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM, defaults to the current month")


def _month(month: str | None) -> str:
    return month or date.today().strftime("%Y-%m")


@router.get("/analytics/overview", tags=["analytics"])
def overview(user: CurrentUser, db: DB, month: str | None = MONTH):
    m = _month(month)
    return cached(user.id, f"overview:{m}:{date.today()}", lambda: analytics.overview(db, user.id, m))


@router.get("/analytics/trends", tags=["analytics"])
def trends(user: CurrentUser, db: DB, month: str | None = MONTH, months: int = Query(6, ge=2, le=24)):
    m = _month(month)
    return cached(user.id, f"trends:{m}:{months}", lambda: analytics.trends(db, user.id, m, months))


@router.get("/notifications", tags=["analytics"])
def notifications(user: CurrentUser, db: DB):
    return cached(user.id, f"notifications:{date.today()}", lambda: analytics.notifications(db, user.id, user.currency))


@router.get("/ai/status", tags=["ai"])
def ai_status(user: CurrentUser):
    settings = get_settings()
    return {"enabled": settings.ai_enabled, "model": settings.ai_model if settings.ai_enabled else None}


@router.post("/ai/categorize", response_model=AICategorizeOut, tags=["ai"])
def ai_categorize(user: CurrentUser, db: DB, create_rules: bool = True):
    try:
        result = ai.categorize_uncategorized(db, user, create_rules=create_rules)
    except ai.AIUnavailable as exc:
        db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    db.commit()
    invalidate_user(user.id)
    return result


@router.post("/ai/ask", response_model=AskOut, tags=["ai"])
def ai_ask(payload: AskIn, user: CurrentUser, db: DB):
    try:
        return AskOut(answer=ai.ask(db, user, payload.question))
    except ai.AIUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
