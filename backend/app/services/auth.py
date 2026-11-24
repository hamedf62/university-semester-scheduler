"""احراز هویت با کوکی امضاشده. بدون JWT و بدون سرویس خارجی."""

import hashlib
import hmac
import os
import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models.auth import Role, User

SECRET = os.getenv("APP_SECRET", "dev-only-change-me")
COOKIE = "scheduler_session"
_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
    )
    return hmac.compare_digest(digest.hex(), expected)


def make_token(user_id: int) -> str:
    signature = hmac.new(SECRET.encode(), str(user_id).encode(), "sha256").hexdigest()
    return f"{user_id}:{signature}"


def read_token(token: str) -> int | None:
    try:
        raw_id, signature = token.split(":", 1)
        user_id = int(raw_id)
    except ValueError:
        return None
    expected = hmac.new(SECRET.encode(), raw_id.encode(), "sha256").hexdigest()
    return user_id if hmac.compare_digest(signature, expected) else None


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "not authenticated")
    user_id = read_token(token)
    if user_id is None:
        raise HTTPException(401, "invalid session")
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, "inactive user")
    return user


def require_role(*roles: Role):
    async def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "insufficient role")
        return user

    return dependency


def scope_faculty(user: User, faculty_id: int | None) -> None:
    if user.role is Role.SCHEDULER:
        return
    if user.faculty_id is None or user.faculty_id != faculty_id:
        raise HTTPException(403, "outside your faculty")
