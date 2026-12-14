"""احراز هویت با کوکی امضاشده. بدون JWT و بدون سرویس خارجی."""

import hashlib
import hmac
import os
import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from sqlmodel import select

from app.models.auth import Role, User, UserProgram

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



# ---------------------------------------------------------------------------
# دامنهٔ رشته‌ها: مدیر گروه و کارشناس فقط به رشته‌های اختصاص‌یافته دسترسی دارند.
# ---------------------------------------------------------------------------

#: نقش‌هایی که روی داده‌های رشته‌ها کار می‌کنند (انتخاب دروس، حضور اساتید).
DEPT_ROLES = (Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT)
#: نقش‌هایی که می‌توانند داده وارد کنند.
DATA_ENTRY_ROLES = (Role.SCHEDULER, *DEPT_ROLES)


async def user_program_ids(session: AsyncSession, user: User) -> set[int] | None:
    """رشته‌های مجاز کاربر؛ `None` یعنی بدون محدودیت (مدیر سامانه)."""
    from app.models import Program

    if user.role is Role.SCHEDULER:
        return None
    if user.role not in DEPT_ROLES:
        return set()
    assigned = set(
        (await session.execute(select(UserProgram.program_id).where(UserProgram.user_id == user.id)))
        .scalars()
        .all()
    )
    if assigned:
        return assigned
    # سازگاری با کاربران قدیمی: بدون تخصیص صریح، همهٔ رشته‌های دانشکده.
    if user.faculty_id is None:
        return set()
    return set(
        (await session.execute(select(Program.id).where(Program.faculty_id == user.faculty_id)))
        .scalars()
        .all()
    )


async def scope_program(session: AsyncSession, user: User, program_id: int) -> None:
    allowed = await user_program_ids(session, user)
    if allowed is not None and program_id not in allowed:
        raise HTTPException(403, "این رشته در دامنهٔ دسترسی شما نیست")


async def scoped_course_ids(session: AsyncSession, user: User) -> set[int] | None:
    """درس‌های رشته‌های مجاز کاربر (طبق سرفصل)؛ `None` = همه."""
    from app.models import CurriculumEntry

    programs = await user_program_ids(session, user)
    if programs is None:
        return None
    if not programs:
        return set()
    return set(
        (
            await session.execute(
                select(CurriculumEntry.course_id).where(CurriculumEntry.program_id.in_(programs))
            )
        )
        .scalars()
        .all()
    )


async def can_edit_teacher(session: AsyncSession, user: User, teacher_id: int) -> bool:
    """استاد خودش، مدیر سامانه، مدیر آموزش، یا مدیر گروه/کارشناسِ رشتهٔ مربوط."""
    from app.models import Course, Teacher, TeacherCourse

    if user.role in (Role.SCHEDULER, Role.EDUCATION_ADMIN):
        return True
    if user.teacher_id is not None and user.teacher_id == teacher_id:
        return True
    if user.role not in DEPT_ROLES:
        return False
    courses = await scoped_course_ids(session, user)
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        return False
    if not teacher.department:
        return True  # استاد هنوز به گروهی نسبت داده نشده؛ تکمیلش با کارشناس است.
    departments = set(
        (await session.execute(select(Course.department).where(Course.id.in_(courses or {0}))))
        .scalars()
        .all()
    )
    if teacher.department in departments:
        return True
    linked = (
        await session.execute(
            select(TeacherCourse.course_id)
            .where(TeacherCourse.teacher_id == teacher_id)
            .where(TeacherCourse.course_id.in_(courses or {0}))
            .limit(1)
        )
    ).first()
    return linked is not None
