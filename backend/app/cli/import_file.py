"""ورود فایل ارائهٔ دروس از خط فرمان.

    python -m app.cli.import_file "/path/to/ensani faculty 4051.xlsx" --term 1405-1

گزینه‌های مهم:
    --project NAME   نام پروژه (پیش‌فرض از نام دانشکده و نیمسال ساخته می‌شود)
    --no-replace     بخش‌های قبلی همان پروژه پاک نشوند (الحاق)
    --users          ساخت کاربران نمونه در صورت خالی بودن جدول کاربر
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select

from app.db import engine, init_db
from app.models.auth import Role, User
from app.services.auth import hash_password
from app.services.import_offerings import import_workbook, parse_workbook

DEFAULT_USERS = [
    ("admin", "مدیر برنامه‌ریزی", Role.SCHEDULER),
    ("expert", "کارشناس گروه", Role.DEPARTMENT_EXPERT),
    ("education", "مدیر آموزش", Role.EDUCATION_ADMIN),
]


def _group_codes_from_offerings(path: str) -> dict[str, set[str]] | None:
    """نقشهٔ «گروه درس → شماره‌های استادی» از XML خام گزارش ۱۲۴۸.

    ستون `C16` در آن گزارش «شمارهٔ استادی- نام» است و `C9` کلید گروه درس.
    """
    import re as _re
    import xml.etree.ElementTree as ET
    from pathlib import Path

    from app.services.import_offerings import normalise

    source = Path(path)
    if not source.is_file():
        return None
    root = ET.fromstring(source.read_text(encoding="utf-8"))
    mapping: dict[str, set[str]] = {}
    for element in root.iter():
        if element.tag.lower().strip() not in {"row", "p", "n", "r"}:
            continue
        group = normalise(element.get("C9", ""))
        found = _re.match(r"\s*(\d+)\s*-", element.get("C16", "").replace("<BR>", ""))
        if group and found:
            mapping.setdefault(group, set()).add(found.group(1))
    return mapping or None


async def run(args: argparse.Namespace) -> None:
    await init_db()
    workbook = parse_workbook(args.path)
    group_codes = _group_codes_from_offerings(args.offerings_xml) if args.offerings_xml else None
    if args.offerings_xml:
        print(
            f"نقشهٔ گروه→استاد از {args.offerings_xml}: "
            f"{len(group_codes or {})} گروه درس"
        )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        result = await import_workbook(
            session,
            workbook,
            project_name=args.project,
            term_code=args.term,
            replace=not args.no_replace,
            group_codes=group_codes,
        )
        print(
            f"پروژه «{result.project_name}» (#{result.project_id}) ساخته شد:\n"
            f"  {result.sections} گروه درس، {result.courses} درس، {result.teachers} استاد، "
            f"{result.rooms} کلاس، {result.departments} گروه آموزشی"
        )
        if result.warnings:
            print(f"  {len(result.warnings)} هشدار:")
            for warning in result.warnings[:10]:
                print(f"   - {warning}")

        if args.users:
            existing = (await session.execute(select(User))).scalars().first()
            if existing:
                print("  کاربران از قبل وجود دارند؛ رمزی تغییر نکرد.")
            else:
                password = os.getenv("SEED_PASSWORD") or secrets.token_urlsafe(9)
                for username, display, role in DEFAULT_USERS:
                    session.add(
                        User(
                            username=username,
                            password_hash=hash_password(password),
                            display_name=display,
                            role=role,
                        )
                    )
                await session.commit()
                print(
                    "  کاربران ساخته شدند: "
                    + " / ".join(username for username, _, _ in DEFAULT_USERS)
                    + f" — رمز: {password}"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="ورود فایل ارائهٔ دروس گلستان")
    parser.add_argument("path")
    parser.add_argument("--term", default="1405-1")
    parser.add_argument("--project", default=None)
    parser.add_argument("--no-replace", action="store_true")
    parser.add_argument("--users", action="store_true")
    parser.add_argument(
        "--offerings-xml",
        default=None,
        help="XML خام گزارش ۱۲۴۸ گلستان؛ برای تفکیک استادان هم‌نام با شمارهٔ استادی",
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()