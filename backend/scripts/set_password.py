"""تنظیم گذرواژهٔ کاربران پیش‌فرض برای استقرار وب."""
import asyncio
import os
import sys

from sqlmodel import select

from app.db import get_session  # noqa: F401  (برای side-effect مدل‌ها)
from app.db import _session_factory
from app.models.auth import User
from app.services.auth import hash_password

DEFAULTS = {
    "admin": os.getenv("ADMIN_PASSWORD", "Scheduler#1405"),
    "expert": os.getenv("EXPERT_PASSWORD", "Expert#1405"),
    "education": os.getenv("EDUCATION_PASSWORD", "Education#1405"),
}


async def main() -> int:
    async with _session_factory() as session:
        users = (await session.execute(select(User))).scalars().all()
        found = {user.username: user for user in users}
        for username, password in DEFAULTS.items():
            user = found.get(username)
            if user is None:
                print(f"{username}: یافت نشد")
                continue
            user.password_hash = hash_password(password)
            session.add(user)
        await session.commit()
        print("به‌روزرسانی شد: " + ", ".join(found))
    return 0


sys.exit(asyncio.run(main()))
