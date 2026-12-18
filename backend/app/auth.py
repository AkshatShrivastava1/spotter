"""Email + password accounts with signed tokens.

Passwords are hashed with scrypt (Python stdlib, memory-hard). Tokens are HS256 JWTs signed
with SPOTTER_JWT_SECRET. Nothing here needs a third-party auth service.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import delete, func
from sqlmodel import Session, select

from .config import get_settings
from .models import LoginAttempt

log = logging.getLogger(__name__)

_N, _R, _P = 2**14, 8, 1
_TOKEN_DAYS = 30
_dev_secret = secrets.token_urlsafe(32)


def _secret() -> str:
    s = get_settings().jwt_secret
    if not s:
        log.warning("SPOTTER_JWT_SECRET not set; using a random dev secret (logins reset on restart)")
        return _dev_secret
    return s


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_N}${_R}${_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _algo, n, r, p, salt, digest = stored.split("$")
        check = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(check, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


# A real scrypt hash of a random password nobody knows. Logins for emails with no account are
# checked against it, so they take as long as a wrong password for a real account: the response
# time can't reveal which emails are registered.
DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


def check_login(password: str, stored_hash: str | None) -> bool:
    """Verify a login, always paying for exactly one scrypt run, account or not."""
    if not stored_hash:
        verify_password(password, DUMMY_HASH)
        return False
    return verify_password(password, stored_hash)


def create_token(user_id: int, version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "ver": version, "iat": now, "exp": now + timedelta(days=_TOKEN_DAYS)}
    return jwt.encode(payload, _secret(), algorithm="HS256")


def token_claims(token: str) -> tuple[int, int] | None:
    """(user id, token version) from a valid token. Tokens from before versions existed count as version 0."""
    try:
        claims = jwt.decode(token, _secret(), algorithms=["HS256"])
        return int(claims["sub"]), int(claims.get("ver", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def user_id_from_token(token: str) -> int | None:
    claims = token_claims(token)
    return claims[0] if claims else None


# ---- brute-force protection: max 5 failed logins per email per 15 minutes ----
# Kept in the database so every server process shares it and it survives restarts and sleeps.
WINDOW_S, MAX_FAILS = 15 * 60, 5


def _email_key(email: str) -> str:
    return hashlib.sha256(email.encode()).hexdigest()


def too_many_attempts(session: Session, email: str, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    recent = session.exec(
        select(func.count()).select_from(LoginAttempt)
        .where(LoginAttempt.email_hash == _email_key(email), LoginAttempt.at > now - WINDOW_S)
    ).one()
    return recent >= MAX_FAILS


def record_failure(session: Session, email: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    session.add(LoginAttempt(email_hash=_email_key(email), at=now))
    # Housekeeping: anything older than the window no longer matters, for anyone.
    session.exec(delete(LoginAttempt).where(LoginAttempt.at <= now - WINDOW_S))
    session.commit()


def clear_failures(session: Session, email: str, commit: bool = True) -> None:
    session.exec(delete(LoginAttempt).where(LoginAttempt.email_hash == _email_key(email)))
    if commit:
        session.commit()
