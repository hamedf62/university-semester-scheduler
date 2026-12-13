from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models.auth import Role, User
from app.services.auth import (
    COOKIE,
    current_user,
    hash_password,
    make_token,
    require_role,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class UserRead(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    faculty_id: int | None
    teacher_id: int | None = None
    must_change_password: bool = False

    @classmethod
    def of(cls, user: User) -> "UserRead":
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role.value if hasattr(user.role, "value") else str(user.role),
            faculty_id=user.faculty_id,
            teacher_id=user.teacher_id,
            must_change_password=user.must_change_password,
        )


@router.post("/login", response_model=UserRead)
async def login(
    payload: LoginRequest, response: Response, session: AsyncSession = Depends(get_session)
):
    user = (
        await session.execute(select(User).where(User.username == payload.username))
    ).scalars().first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "نام کاربری یا رمز عبور نادرست است")
    response.set_cookie(
        COOKIE, make_token(user.id), httponly=True, samesite="lax", max_age=8 * 3600
    )
    return UserRead.of(user)


@router.post("/logout", status_code=204)
async def logout(response: Response):
    response.delete_cookie(COOKIE)


@router.get("/me", response_model=UserRead)
async def me(user: User = Depends(current_user)):
    return UserRead.of(user)


class CreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: str
    role: Role = Role.DEPARTMENT_EXPERT
    faculty_id: int | None = None


@router.post("/users", response_model=UserRead, status_code=201)
async def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(require_role(Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    existing = (
        await session.execute(select(User).where(User.username == payload.username))
    ).scalars().first()
    if existing:
        raise HTTPException(409, "username exists")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role=payload.role,
        faculty_id=payload.faculty_id,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return UserRead.of(user)


@router.get("/users", response_model=list[UserRead])
async def list_users(
    admin: User = Depends(require_role(Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    rows = (await session.execute(select(User))).scalars().all()
    return [UserRead.of(row) for row in rows]


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password", response_model=UserRead)
async def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """هر کاربر رمز خودش را عوض می‌کند (استادان پس از اولین ورود)."""
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(400, "رمز فعلی نادرست است.")
    if len(payload.new_password) < 6:
        raise HTTPException(422, "رمز جدید باید دست‌کم ۶ نویسه باشد.")
    if payload.new_password == payload.current_password:
        raise HTTPException(422, "رمز جدید باید با رمز فعلی متفاوت باشد.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return UserRead.of(user)
