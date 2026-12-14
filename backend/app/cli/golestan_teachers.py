"""دریافت فهرست کامل اساتید از وب‌سرویس گلستان و همگام‌سازی با پایگاه‌داده.

    # بررسی تنظیمات و دسترسی
    python -m app.cli.golestan_teachers --check

    # پیش‌نمایش تفاوت‌ها (هیچ چیز نوشته نمی‌شود) + ذخیرهٔ فهرست خام
    python -m app.cli.golestan_teachers --json teachers.json

    # اعمال روی پایگاه‌داده
    python -m app.cli.golestan_teachers --apply

    # وقتی سرور به گلستان دسترسی ندارد: روی ماشینِ داخل ایران اجرا کنید
    #   python -m app.cli.golestan_teachers --json teachers.json
    # و فایل را این‌جا وارد کنید:
    python -m app.cli.golestan_teachers --from-json teachers.json --apply

تنظیمات از `backend/.env` یا محیط خوانده می‌شود:

    GOLESTAN_LOGIN=...        نام کاربری وب‌سرویس
    GOLESTAN_PASS=...         رمز
    GOLESTAN_SEC_1131=...     کد امنیتی گزارش اطلاعات استاد (اختیاری)
    GOLESTAN_PROXY=http://... پروکسی اختیاری برای رسیدن به میزبان دانشگاه
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select

from app.db import engine, init_db
from app.models import Teacher
from app.services.golestan import (
    GolestanError,
    GolestanSettings,
    GolestanTeacher,
    apply_plan,
    fetch_teachers,
    fetch_teachers_xml,
    plan_sync,
)
from app.services.migrations import ensure_schema


def _filters(args: argparse.Namespace) -> dict[int, tuple[str, str]] | None:
    filters: dict[int, tuple[str, str]] = {}
    if args.faculty:
        filters[4] = (args.faculty, args.faculty)  # دانشکده استاد
    if args.dept:
        filters[6] = (args.dept, args.dept)  # گروه آموزشی استاد
    return filters or None


def _print_plan(plan, rows: list[GolestanTeacher]) -> None:
    summary = plan.summary()
    print(
        f"دریافت‌شده از گلستان: {summary['sources']} استاد\n"
        f"  جدید: {summary['creates']}   تغییر: {summary['updates']}   "
        f"بی‌تغییر: {summary['unchanged']}   غیرفعال: {summary['deactivations']}   "
        f"تعارض: {summary['conflicts']}"
    )
    for row in plan.creates[:10]:
        print(f"  + {row.name}  کد {row.code or '—'}  {row.department or ''}".rstrip())
    if len(plan.creates) > 10:
        print(f"  … و {len(plan.creates) - 10} استاد جدید دیگر")
    for update in plan.updates[:10]:
        fields = "، ".join(sorted(update.changes))
        print(f"  ~ {update.teacher.name}: {fields}")
    if len(plan.updates) > 10:
        print(f"  … و {len(plan.updates) - 10} تغییر دیگر")
    for teacher in plan.deactivations[:10]:
        print(f"  - غیرفعال: {teacher.name}")
    if len(plan.deactivations) > 10:
        print(f"  … و {len(plan.deactivations) - 10} استاد دیگر غیرفعال می‌شود")
    for conflict in plan.conflicts[:10]:
        print(f"  ! {conflict}")
    if len(plan.conflicts) > 10:
        print(f"  … و {len(plan.conflicts) - 10} تعارض دیگر")
    if not rows:
        print("  (هیچ رکوردی برنگشت — فیلتر یا دسترسی گزارش را بررسی کنید)")


async def run(args: argparse.Namespace) -> int:
    settings = GolestanSettings.from_env(url=args.url, timeout=args.timeout)

    if args.check:
        print(f"آدرس وب‌سرویس: {settings.url}")
        print(f"نام کاربری: {'تنظیم شده' if settings.login else 'تنظیم نشده'}")
        print(f"رمز: {'تنظیم شده' if settings.password else 'تنظیم نشده'}")
        print(f"کد امنیتی: {'تنظیم شده' if settings.sec else 'تنظیم نشده'}")
        print(f"پروکسی: {'تنظیم شده' if settings.proxy else 'بدون پروکسی'}")
        if not settings.configured:
            print("نتیجه: تنظیمات ناقص است (GOLESTAN_LOGIN/GOLESTAN_PASS).")
            return 2

    await init_db()
    await ensure_schema(engine)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    if args.from_json:
        payload = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        rows = [GolestanTeacher.from_dict(item) for item in payload]
        print(f"خوانده شد از {args.from_json}: {len(rows)} استاد")
    else:
        if not settings.configured:
            print(
                "خطا: GOLESTAN_LOGIN و GOLESTAN_PASS تنظیم نشده‌اند؛ "
                "backend/.env را ببینید.",
                file=sys.stderr,
            )
            return 2
        try:
            if args.raw:
                xml_text = await fetch_teachers_xml(settings, filters=_filters(args))
                Path(args.raw).write_text(xml_text, encoding="utf-8")
                print(f"پاسخ خام در {args.raw} ذخیره شد.")
            rows = await fetch_teachers(settings, filters=_filters(args))
        except GolestanError as exc:
            print(f"خطای گلستان: {exc}", file=sys.stderr)
            return 2

    if args.limit:
        rows = rows[: args.limit]
    if args.json:
        Path(args.json).write_text(
            json.dumps([row.to_dict() for row in rows], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"فهرست {len(rows)} استاد در {args.json} ذخیره شد.")
    if args.csv:
        fields = [
            "code", "first_name", "last_name", "national_code",
            "faculty", "department", "rank", "employment", "email", "mobile",
        ]
        with Path(args.csv).open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow(row.to_dict())
        print(f"فهرست {len(rows)} استاد در {args.csv} ذخیره شد.")

    if args.check:
        print("نتیجه: اتصال و پاسخ وب‌سرویس سالم است.")
        return 0

    async with factory() as session:
        teachers = list((await session.execute(select(Teacher))).scalars().all())
        print(f"اساتید فعلی پایگاه‌داده: {len(teachers)}")
        # غیرفعال‌سازی فقط برای دریافتِ کامل و بدون فیلتر/محدودیت امن است؛
        # پاسخ فیلترشده یا بریده بخشی از اساتید را دارد.
        deactivate = bool(args.deactivate_missing) and not (
            args.faculty or args.dept or args.limit
        )
        if args.deactivate_missing and not deactivate:
            print(
                "هشدار: با فیلتر/محدودیت، غیرفعال‌سازی غایبان انجام نمی‌شود.",
                file=sys.stderr,
            )
        plan = plan_sync(teachers, rows, deactivate_missing=deactivate)
        _print_plan(plan, rows)
        if not args.apply:
            print("\nحالت پیش‌نمایش — برای نوشتن، دوباره با --apply اجرا کنید.")
            return 0
        result = await apply_plan(session, plan)
        print(
            f"\nثبت شد: {result.created} استاد جدید، {result.updated} به‌روزرسانی، "
            f"{result.deactivated} غیرفعال، {len(result.skipped)} رد‌شده، "
            f"{len(result.conflicts)} تعارض."
        )
        for line in result.skipped[:10]:
            print(f"  - {line}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="همگام‌سازی فهرست اساتید از گلستان")
    parser.add_argument("--apply", action="store_true", help="نوشتن در پایگاه‌داده")
    parser.add_argument("--check", action="store_true", help="فقط بررسی تنظیمات/اتصال")
    parser.add_argument("--json", help="ذخیرهٔ فهرست دریافتی در این فایل JSON")
    parser.add_argument("--csv", help="ذخیرهٔ فهرست دریافتی در این فایل CSV")
    parser.add_argument("--from-json", help="استفاده از فهرست ذخیره‌شده به‌جای فراخوانی وب‌سرویس")
    parser.add_argument("--raw", help="ذخیرهٔ پاسخ خام XML")
    parser.add_argument("--faculty", help="فیلتر دانشکده (کد دانشکده در گلستان)")
    parser.add_argument("--dept", help="فیلتر گروه آموزشی (کد/نام گروه در گلستان)")
    parser.add_argument("--url", help="آدرس وب‌سرویس (پیش‌فرض GOLESTAN_URL)")
    parser.add_argument("--timeout", type=int, help="مهلت هر درخواست به ثانیه")
    parser.add_argument("--limit", type=int, help="فقط N رکورد اول (برای آزمایش)")
    parser.add_argument(
        "--deactivate-missing",
        action="store_true",
        help="اساتیدِ نیامده در دریافتِ کامل را غیرفعال کن (حذف نمی‌شوند)",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()