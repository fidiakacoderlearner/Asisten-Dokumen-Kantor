"""FastAPI router for authentication (POST /api/v1/auth/login)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.auth import (
    create_access_token,
    decode_access_token,
    get_current_user,
    unauthorized_error,
    forbidden_error,
    verify_password,
)
from app.config import settings
from app.db import SessionLocal, get_db
from app.errors import ApiError
from app.models.user import User
from app.schemas.api import LoginRequest, LoginResponse
from app.config import settings
from app.db import SessionLocal, get_db
from app.errors import ApiError
from app.models.user import User
from app.schemas.api import LoginRequest, LoginResponse

router = APIRouter()


@router.post("/api/v1/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest, db=Depends(get_db)):
    """Seeded demo accounts only – no registration."""
    user = db.scalar(
        select(User).where(User.username == request.username)
    )
    # Use the same error for both wrong username and wrong password
    generic_error = unauthorized_error("Username atau password salah.")

    if user is None:
        raise generic_error

    if not verify_password(request.password, user.password_hash):
        raise generic_error

    token = create_access_token(user)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        role=user.role,
    )
