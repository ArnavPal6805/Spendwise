"""Refresh-token sessions with rotation and reuse detection.

Login issues a refresh token (httpOnly cookie) and a short-lived access token (kept in
memory by the SPA). Each refresh revokes the presented token and issues a new one in the
same family. If an already-revoked token is presented again, someone has replayed a stolen
token, so the whole family is revoked and the user has to sign in again.
"""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.security import hash_token, new_refresh_token
from ..models import RefreshToken, User


class InvalidSession(Exception):
    pass


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite returns naive datetimes


def issue(db: Session, user: User, user_agent: str | None = None, family_id: str | None = None) -> str:
    raw, digest = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=digest,
            family_id=family_id or secrets.token_hex(16),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_expire_days),
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    db.flush()
    return raw


def rotate(db: Session, raw: str, user_agent: str | None = None) -> tuple[User, str]:
    token = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))).first()
    if token is None:
        raise InvalidSession("Unknown session")
    now = datetime.now(UTC)
    if token.revoked_at is not None:
        revoke_family(db, token.family_id)  # replay of a rotated token: assume theft
        db.commit()
        raise InvalidSession("Session reuse detected")
    if _aware(token.expires_at) <= now:
        raise InvalidSession("Session expired")
    token.revoked_at = now
    user = db.get(User, token.user_id)
    if user is None:
        raise InvalidSession("Unknown user")
    return user, issue(db, user, user_agent, token.family_id)


def revoke(db: Session, raw: str) -> None:
    token = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))).first()
    if token:
        revoke_family(db, token.family_id)


def revoke_family(db: Session, family_id: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def revoke_all(db: Session, user_id: int) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
