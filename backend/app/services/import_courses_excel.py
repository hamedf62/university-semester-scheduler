"""واردات فهرست دروس گلستان از فایل اکسل (یا ردیف‌های جدولی)."""

from __future__ import annotations

import io
import re
from typing import Iterable, Sequence

from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Course, Faculty, Program
from app.models.enums import Degree
from app.services.teacher_identity import normalise

_NON_SCHEDULABLE_MODES = ("پایان", "رساله", "کارآموز", "پروژه", "کارورز")
_NON_SCHEDULABLE_TYPES = ("امتحان جامع",)


def _clean(value: object) -> str:
    if value is None:
        return ""
    return normalise(str(value), digits=True)


def _parse_float(value: object) -> float:
    text = _clean(value).replace("/", ".").replace("٫", ".").replace(",", ".")
    if not text:
        return 0.0
    m = re.search(r"\d+(?:\.\d+)?", text)
    return float(m.group(0)) if m else 0.0


def _parse_int(value: object, default: int = 0) -> int:
    val = _parse_float(value)
    return int(round(val)) if val else default


def _infer_room_type(name: str, tuition_type: str, is_lab_flag: str, practical: float) -> str:
    if is_lab_flag == "است" or "آزمایشگاه" in tuition_type or name.startswith("آز ") or "آزمایشگاه" in name:
        return "lab"
    if "کارگاه" in tuition_type or "کارگاه" in name:
        return "workshop"
    if practical > 0 and any(k in name for k in ("کامپیوتر", "رایانه", "نرم افزار", "نرم‌افزار", "برنامه نویسی")):
        return "computer_site"
    return "normal"


def _is_schedulable(units_total: int, course_mode: str, course_type: str, tuition_type: str) -> bool:
    if units_total <= 0:
        return False
    combined = f"{course_mode} {tuition_type}"
    if any(tok in combined for tok in _NON_SCHEDULABLE_MODES):
        return False
    if any(tok in course_type for tok in _NON_SCHEDULABLE_TYPES):
        return False
    return True


def _degree_enum(degree_level: str) -> Degree:
    if "دکتر" in degree_level:
        return Degree.PHD
    if "تکمیلی" in degree_level or "ارشد" in degree_level:
        return Degree.MASTER
    if "کاردانی" in degree_level:
        return Degree.ASSOCIATE
    return Degree.BACHELOR


async def import_course_rows(
    session: AsyncSession,
    rows: Iterable[Sequence[object]],
) -> dict[str, int | list[str]]:
    """ردیف‌های اکسل فهرست دروس گلستان را در پایگاه داده ذخیره/به‌روزرسانی می‌کند."""
    faculties_by_code = {
        f.code: f for f in (await session.execute(select(Faculty))).scalars().all()
    }
    courses_by_code = {
        c.code: c for c in (await session.execute(select(Course))).scalars().all()
    }
    programs_by_code = {
        p.code: p for p in (await session.execute(select(Program))).scalars().all()
    }

    created = 0
    updated = 0
    skipped = 0
    departments_seen: set[str] = set()
    faculties_created = 0
    programs_created = 0

    for idx, raw_row in enumerate(rows):
        row = list(raw_row)
        if len(row) < 8:
            continue
        code = _clean(row[4])
        name = _clean(row[5])
        # رد کردن سطر عنوان
        if idx == 0 or not code or not name or code == "شماره درس":
            continue

        fac_code = _clean(row[0]) or "00"
        fac_name = _clean(row[1]) or f"دانشکده {fac_code}"
        dept_code = _clean(row[2])
        dept_name = _clean(row[3])
        if dept_name:
            departments_seen.add(dept_name)

        faculty = faculties_by_code.get(fac_code)
        if faculty is None:
            faculty = Faculty(code=fac_code, name=fac_name)
            session.add(faculty)
            await session.flush()
            faculties_by_code[fac_code] = faculty
            faculties_created += 1

        # ساخت رشتهٔ پیش‌فرض برای سلسله‌مراتب دانشکده > گروه > رشته در صورت نبود
        if dept_code and dept_name:
            prog_code = f"{fac_code}-{dept_code}"
            if prog_code not in programs_by_code:
                prog = Program(
                    code=prog_code,
                    name=dept_name,
                    faculty_id=faculty.id,
                    degree=Degree.BACHELOR,
                )
                session.add(prog)
                await session.flush()
                programs_by_code[prog_code] = prog
                programs_created += 1

        theory = _parse_float(row[6])
        practical = _parse_float(row[7])
        total_units = min(24, max(0, int(round(theory + practical))))
        practical_units = min(24, max(0, int(round(practical))))

        max_cap = _parse_int(row[14] if len(row) > 14 else 0, 0)
        min_cap = _parse_int(row[15] if len(row) > 15 else 0, 0)
        course_type = _clean(row[17] if len(row) > 17 else "")
        tuition_type = _clean(row[18] if len(row) > 18 else "")
        is_lab_flag = _clean(row[21] if len(row) > 21 else "")
        course_mode = _clean(row[22] if len(row) > 22 else "") or "عادی"
        degree_level = _clean(row[23] if len(row) > 23 else "")
        status_text = _clean(row[27] if len(row) > 27 else "فعال")

        is_active = status_text != "غیرفعال"
        schedulable = _is_schedulable(total_units, course_mode, course_type, tuition_type)
        room_type = _infer_room_type(name, tuition_type, is_lab_flag, practical)

        min_pop = max(1, min_cap) if min_cap > 0 else 5
        max_pop = max(min_pop, max_cap) if max_cap > 0 else 60

        existing = courses_by_code.get(code)
        if existing is None:
            course = Course(
                code=code,
                name=name,
                units=total_units,
                units_practical=practical_units,
                required_room_type=room_type,
                min_population=min_pop,
                max_population=max_pop,
                department=dept_name,
                department_code=dept_code,
                degree_level=degree_level,
                course_type=course_type,
                course_mode=course_mode,
                is_active=is_active,
                is_schedulable=schedulable,
                faculty_id=faculty.id,
            )
            session.add(course)
            courses_by_code[code] = course
            created += 1
        else:
            existing.name = name
            existing.units = total_units
            existing.units_practical = practical_units
            existing.required_room_type = room_type
            existing.min_population = min_pop
            existing.max_population = max_pop
            existing.department = dept_name
            existing.department_code = dept_code
            existing.degree_level = degree_level
            existing.course_type = course_type
            existing.course_mode = course_mode
            existing.is_active = is_active
            existing.is_schedulable = schedulable
            existing.faculty_id = faculty.id
            session.add(existing)
            updated += 1

    await session.commit()
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "faculties_created": faculties_created,
        "programs_created": programs_created,
        "departments": sorted(departments_seen),
    }


async def import_courses_xlsx(session: AsyncSession, content: bytes) -> dict[str, int | list[str]]:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    return await import_course_rows(session, rows)
