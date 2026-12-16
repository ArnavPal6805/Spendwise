from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select

from ...core.cache import invalidate_user, rate_limited
from ...core.config import get_settings
from ...core.security import create_access_token, hash_password, verify_password
from ...models import Transaction, User
from ...schemas import LoginIn, PasswordChange, RegisterIn, TokenOut, UserOut, UserUpdate
from ...services import sessions
from ...services.defaults import seed_user_defaults
from ..deps import DB, CurrentUser

router = APIRouter(tags=["auth"])
COOKIE_PATH = f"{get_settings().api_prefix}/auth"


def _set_refresh_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.refresh_cookie_name,
        raw,
        max_age=settings.refresh_token_expire_days * 86400,
        httponly=True,  # page JavaScript can never read it
        secure=settings.secure_cookies,
        samesite=settings.cookie_samesite,
        path=COOKIE_PATH,  # only sent to /api/auth/*, not to every API call
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        settings.refresh_cookie_name,
        path=COOKIE_PATH,
        secure=settings.secure_cookies,
        httponly=True,
        samesite=settings.cookie_samesite,
    )


def _start_session(db, user: User, request: Request, response: Response) -> TokenOut:
    _set_refresh_cookie(response, sessions.issue(db, user, request.headers.get("user-agent")))
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/auth/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, response: Response, db: DB):
    email = payload.email.lower()
    if db.scalars(select(User).where(func.lower(User.email) == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        currency=payload.currency.upper(),
    )
    db.add(user)
    db.flush()
    seed_user_defaults(db, user)
    return _start_session(db, user, request, response)


@router.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, response: Response, db: DB):
    client_ip = request.client.host if request.client else "unknown"
    if rate_limited(f"login:{client_ip}", get_settings().login_rate_limit_per_minute):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Wait a minute and retry.")
    user = db.scalars(select(User).where(func.lower(User.email) == payload.email.lower())).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")
    return _start_session(db, user, request, response)


@router.post("/auth/refresh", response_model=TokenOut)
def refresh(
    request: Request,
    response: Response,
    db: DB,
    sw_refresh: str | None = Cookie(None, alias=get_settings().refresh_cookie_name),
):
    """Exchange the refresh cookie for a new access token (and a rotated cookie)."""
    if not sw_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No active session.")
    try:
        user, raw = sessions.rotate(db, sw_refresh, request.headers.get("user-agent"))
    except sessions.InvalidSession as exc:
        failure = JSONResponse({"detail": f"Please sign in again ({exc})."}, status.HTTP_401_UNAUTHORIZED)
        _clear_refresh_cookie(failure)
        return failure
    db.commit()
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, db: DB, sw_refresh: str | None = Cookie(None, alias=get_settings().refresh_cookie_name)):
    if sw_refresh:
        sessions.revoke(db, sw_refresh)
        db.commit()
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(payload: UserUpdate, user: CurrentUser, db: DB):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    invalidate_user(user.id)
    return user


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: PasswordChange, user: CurrentUser, db: DB):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    sessions.revoke_all(db, user.id)  # sign out every other device
    db.commit()


@router.delete("/me/transactions")
def delete_all_transactions(user: CurrentUser, db: DB):
    """Wipe imported data but keep the account, categories and rules."""
    result = db.execute(delete(Transaction).where(Transaction.user_id == user.id))
    db.commit()
    invalidate_user(user.id)
    return {"deleted": result.rowcount}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: CurrentUser, db: DB):
    db.delete(user)
    db.commit()
