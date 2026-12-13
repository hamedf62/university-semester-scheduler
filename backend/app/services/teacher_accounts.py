"""ساخت خودکار حساب ورود برای اساتید: نام کاربری و رمز پیش‌فرض = کد ملی."""

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Teacher
from app.models.auth import Role, User
from app.services.auth import hash_password


@dataclass
class AccountsResult:
    created: int = 0
    existing: int = 0
    conflicts: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "created": self.created,
            "existing": self.existing,
            "conflicts": self.conflicts[:20],
        }


async def provision_teacher_accounts(session: AsyncSession) -> AccountsResult:
    """برای هر استادِ دارای کد ملی که حساب ندارد، حساب می‌سازد (commit در پایان).

    حساب‌های موجود هرگز بازنویسی نمی‌شوند؛ پس رمزِ تغییریافتهٔ استاد با همگام‌سازی
    دوباره به کد ملی برنمی‌گردد.
    """
    result = AccountsResult()
    teachers = (
        await session.execute(select(Teacher).where(Teacher.national_code.is_not(None)))
    ).scalars().all()
    users = (await session.execute(select(User))).scalars().all()
    linked = {u.teacher_id for u in users if u.teacher_id is not None}
    by_username = {u.username: u for u in users}

    for teacher in teachers:
        national = (teacher.national_code or "").strip()
        if not national:
            continue
        if teacher.id in linked:
            result.existing += 1
            continue
        clash = by_username.get(national)
        if clash is not None:
            result.conflicts.append(
                f"نام کاربری «{national}» برای «{teacher.name}» قبلاً به حساب دیگری تعلق دارد."
            )
            continue
        user = User(
            username=national,
            password_hash=hash_password(national),
            display_name=teacher.name,
            role=Role.TEACHER,
            faculty_id=teacher.faculty_id,
            department=teacher.department or "",
            teacher_id=teacher.id,
            is_active=teacher.is_active,
            must_change_password=True,
        )
        session.add(user)
        by_username[national] = user
        linked.add(teacher.id)
        result.created += 1
    await session.commit()
    return result
