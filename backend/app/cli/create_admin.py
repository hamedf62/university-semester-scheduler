"""ساخت نخستین حساب «مدیر سامانه» برای نصب تازه.

نصب تازه هیچ کاربری ندارد و ساخت کاربر از API خودش نیازمند ورود مدیر است؛
پس اولین حساب فقط از همین فرمان ساخته می‌شود. مقادیر از محیط خوانده
می‌شوند تا رمز در تاریخچهٔ شل یا فرمان `docker compose run` نماند:

    docker compose run --rm -e ADMIN_PASSWORD='...' backend python -m app.cli.create_admin

اگر کاربری با همان نام از قبل باشد، هیچ چیز بازنویسی نمی‌شود (خروج با کد ۱)
تا اجرای دوباره رمز موجود را پاک نکند. حساب تازه `must_change_password`
دارد و در نخستین ورود رمز را عوض می‌کند.
"""

from __future__ import annotations

import asyncio
import os
import sys

from sqlmodel import func, select

from app.db import _session_factory, init_db
from app.models.auth import Role, User
from app.services.auth import hash_password

#: نام نمایشی پیش‌فرض؛ با `ADMIN_DISPLAY_NAME` قابل تغییر است.
DEFAULT_DISPLAY_NAME = "مدیر سامانه"


async def create_admin(*, username: str, password: str, display_name: str) -> int:
    """حساب مدیر را می‌سازد؛ اگر نام کاربری گرفته شده باشد، دست نمی‌زند."""
    if len(password) < 8:
        print("رمز عبور باید دست‌کم ۸ نویسه باشد.", file=sys.stderr)
        return 2

    await init_db()
    async with _session_factory() as session:
        existing = (
            await session.execute(select(User).where(User.username == username))
        ).scalars().first()
        if existing is not None:
            print(
                f"کاربر «{username}» از قبل وجود دارد؛ چیزی تغییر نکرد. "
                "برای بازنشانی رمز از پنل مدیریت استفاده کنید.",
                file=sys.stderr,
            )
            return 1

        total = (await session.execute(select(func.count()).select_from(User))).scalar_one()
        session.add(
            User(
                username=username,
                password_hash=hash_password(password),
                display_name=display_name,
                role=Role.SCHEDULER,
                must_change_password=True,
            )
        )
        await session.commit()

    if total:
        print(f"حساب مدیر «{username}» ساخته شد ({total} کاربر دیگر از قبل بودند).")
    else:
        print(f"نخستین حساب مدیر «{username}» ساخته شد.")
    print("در نخستین ورود، رمز عبور باید تغییر کند.")
    return 0


def main(argv: list[str] | None = None) -> int:
    del argv
    username = (os.getenv("ADMIN_USERNAME") or "admin").strip()
    password = os.getenv("ADMIN_PASSWORD") or ""
    display_name = os.getenv("ADMIN_DISPLAY_NAME") or DEFAULT_DISPLAY_NAME
    if not password:
        print(
            "متغیر ADMIN_PASSWORD تعیین نشده است.\n"
            "نمونه:\n"
            "  docker compose run --rm -e ADMIN_PASSWORD='...' backend "
            "python -m app.cli.create_admin",
            file=sys.stderr,
        )
        return 2
    return asyncio.run(
        create_admin(username=username, password=password, display_name=display_name)
    )


if __name__ == "__main__":
    raise SystemExit(main())
