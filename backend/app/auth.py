"""Authentication helpers: pwdlib password hashing and JWT token handling.

Follows docs/DECISIONS.md and docs/SECURITY.md. Passwords are hashed with
Argon2 (pwdlib). Tokens are signed with HS256 via PyJWT and carry user role for
RBAC enforcement.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt as pyjwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal, get_db
from app.errors import forbidden_error, unauthorized_error
from app.models.user import User

# --- Password hashing (Argon2 via pwdlib) ---
password_hasher = PasswordHash((Argon2Hasher(),))


def hash_password(plain: str) -> str:
    """Return an Argon2 hash for *plain*."""
    return password_hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if *plain* matches *hashed*."""
    return password_hasher.verify(plain, hashed)


# --- JWT tokens ---
def create_access_token(user: User, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT for *user*.  ``expires_delta`` overrides the
    default ACCESS_TOKEN_EXPIRE_MINUTES value (used mainly by tests to create
    expired tokens)."""
    secret = settings.require_jwt_secret()
    now = datetime.now(timezone.utc)
    exp = now + (expires_delta if expires_delta else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "iat": now,
        "exp": exp,
    }
    return pyjwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    """Decode a JWT and return its payload.  Raises on expiry or tampering."""
    secret = settings.require_jwt_secret()
    return pyjwt.decode(token, secret, algorithms=["HS256"])


# --- FastAPI security dependencies ---

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: SessionLocal = Depends(get_db),
) -> User:
    """Return the authenticated *User* from the Bearer token, or raise 401."""
    if credentials is None or credentials.scheme is None or credentials.scheme.lower() != "bearer":
        raise unauthorized_error("Token tidak ada atau format salah")

    try:
        payload = decode_access_token(credentials.credentials)
    except pyjwt.ExpiredSignatureError:
        raise unauthorized_error("Token sudah kadaluarsa")
    except pyjwt.InvalidTokenError as exc:
        raise unauthorized_error("Token tidak valid") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise unauthorized_error("Token tidak memiliki payload identitas")

    user = db.scalar(select(User).where(User.id == UUID(user_id)))
    if user is None:
        raise unauthorized_error("User tidak ditemukan")

    return user


def require_roles(*allowed: str):
    """FastAPI dependency that raises 403 if the current user's role is not
    among *allowed*."""

    async def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise forbidden_error(f"Role '{current_user.role}' tidak memiliki izin ini")
        return current_user

    return checker
