from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from .auth import token_claims
from .db import get_session
from .models import User

_bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                 session: Session = Depends(get_session)) -> User:
    """Every app endpoint needs `Authorization: Bearer <token>` from /auth/signup or /auth/login."""
    claims = token_claims(creds.credentials) if creds else None
    user = session.get(User, claims[0]) if claims else None
    # A token issued before the last password change is no longer accepted.
    if not user or claims[1] != user.token_version:
        raise HTTPException(401, "Please log in again.", headers={"WWW-Authenticate": "Bearer"})
    return user
