"""بازنشانی گذرواژهٔ یک کاربر موجود از داخل ایمیج.

اگر رمز مدیر گم شود، API و پنل مدیریت راهی برای ورود ندارند. این فرمان
بدون نیاز به ورود، رمز یک کاربر موجود را بازنشانی می‌کند و کاربر را ملزم
به تغییر آن در نخستین ورود می‌کند. کاربر تازه نمی‌سازد:

    docker compose run --rm -e PASSWORD='new-strong-password' backend \\
      python -m app.cli.set_password --username admin

گذرواژه فقط از محیط خوانده می‌شود تا در تاریخچهٔ شل یا `docker inspect`
نماند.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from sqlmodel import select

from app.db import _session_factory, init_db
from app.models.auth import User
from app.services.auth import hash_password

MIN_LENGTH = 8


async def reset(username: str, password: str) -> int:
    if len(password) < MIN_LENGTH:
        print(f"رمز عبور باید دست‌کم {MIN_LENGTH} نویسه باشد.", file=sys.stderr)
        return 2

    await init_db()
    async with _session_factory() as session:
        user = (
            await session.execute(select(User).where(User.username == username))
        ).scalars().first()
        if user is None:
            print(
                f"کاربر «{username}» پیدا نشد؛ این فرمان فقط رمز کاربر موجود را "
                "بازنشانی می‌کند. برای ساخت نخستین مدیر از app.cli.create_admin "
                "استفاده کنید.",
                file=sys.stderr,
            )
            return 1
        user.password_hash = hash_password(password)
        user.must_change_password = True
        session.add(user)
        await session.commit()

    print(f"رمز «{username}» بازنشانی شد؛ در ورود بعدی باید تغییر کند.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    args = parser.parse_args(argv)
    password = os.getenv("PASSWORD") or ""
    if not password:
        print(
            "متغیر PASSWORD تعیین نشده است.\n"
            "نمونه:\n"
            "  docker compose run --rm -e PASSWORD='...' backend "
            "python -m app.cli.set_password --username admin",
            file=sys.stderr,
        )
        return 2
    return asyncio.run(reset(args.username, password))


if __name__ == "__main__":
    raise SystemExit(main())
