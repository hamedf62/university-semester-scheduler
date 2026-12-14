"""همگام‌سازی کاتالوگ (دروس و کلاس‌ها) از گزارش ۱۲۴۸ گلستان.

گزارش ۱۲۴۸ هر «گروه درس» یک ترم را برمی‌گرداند و در همان ردیف، نام درس،
واحد، گروه آموزشی و متن زمان/مکان را دارد. این ماژول فقط کاتالوگ سراسری را
می‌سازد:

* `Course` — با کد درس یکتا؛ نام/واحد/واحد عملی/گروه آموزشی/دانشکده.
* `Classroom` — از متن مکان جلسه‌ها؛ ظرفیت از بیشترین جمعیت ثبت‌نامی.

هیچ `Section`، `CohortCourse` یا برنامهٔ هفتگی‌ای ساخته نمی‌شود: گروه درس به
ترم و رشته وابسته است و باید با صفحهٔ «دروس قابل ارائه» انتخاب شود.

همهٔ منطق تفاوت در `plan_catalog` خالص است (بدون DB/HTTP) تا پیش‌نمایش هیچ
نوشتنی نداشته باشد و تست آن ساده باشد.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Classroom, Course, Faculty
from app.services.golestan import FacultyIndex, GolestanOffering
from app.services.import_offerings import places_of, room_of, to_int
from app.services.teacher_identity import normalise

#: بالاترین ظرفیت منطقی؛ ظرفیت کمتر از جمعیت خطای precheck می‌دهد.
DEFAULT_CAPACITY_HEADROOM = 5
#: کلاس‌های بزرگ (سالن/آمفی) حداقل این ظرفیت را می‌گیرند.
HALL_FLOOR = 80
ROOM_FLOOR = 20

#: `1212268_01` → `1212268`؛ همان قاعدهٔ فایل ورودی (کد درس پیش از `_`).
_COURSE_CODE_RE = re.compile(r"^\s*(\d+)(?:[_-].*)?$")


def course_code(course_group: str) -> str:
    """کد درس را از «شماره_گروه» گزارش ۱۲۴۸ جدا می‌کند.

    کد بدون جداکننده (`1212268`) دست‌نخورده می‌ماند. ورودی بدون شمارهٔ
    ابتدایی برمی‌گردد تا هیچ درسی بی‌دلیل حذف نشود.
    """
    text = normalise(course_group)
    if not text:
        return ""
    match = _COURSE_CODE_RE.match(text)
    return match.group(1) if match else text


@dataclass
class PlannedCourse:
    code: str
    name: str
    units: int
    units_practical: int
    department: str
    faculty: str
    existing: Course | None = None
    changes: dict[str, object] = field(default_factory=dict)


@dataclass
class PlannedRoom:
    code: str
    name: str
    kind: str
    capacity: int
    faculty: str
    existing: Classroom | None = None
    changes: dict[str, object] = field(default_factory=dict)


@dataclass
class CatalogPlan:
    courses_created: list[PlannedCourse] = field(default_factory=list)
    courses_updated: list[PlannedCourse] = field(default_factory=list)
    courses_unchanged: int = 0
    rooms_created: list[PlannedRoom] = field(default_factory=list)
    rooms_updated: list[PlannedRoom] = field(default_factory=list)
    rooms_unchanged: int = 0
    conflicts: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(
            self.courses_created
            or self.courses_updated
            or self.rooms_created
            or self.rooms_updated
        )

    def summary(self) -> dict:
        return {
            "courses_creates": len(self.courses_created),
            "courses_updates": len(self.courses_updated),
            "courses_unchanged": self.courses_unchanged,
            "rooms_creates": len(self.rooms_created),
            "rooms_updates": len(self.rooms_updated),
            "rooms_unchanged": self.rooms_unchanged,
            "conflicts": len(self.conflicts),
        }


def _course_specs(rows: list[GolestanOffering]) -> dict[str, dict]:
    """یک مشخصات برای هر کد درس؛ جمعیت و مکان برای ظرفیت کلاس جدا جمع می‌شود.

    `course_group` در گزارش ۱۲۴۸ همان «شماره_گروه» است (`1212268_01`): بخش
    عددیِ پیش از `_` کد درس است و پس از آن شمارهٔ گروه. اگر کلید را عیناً
    نگه داریم، برای هر گروه یک درس جدا ساخته می‌شود (۳٬۰۴۵ «درس» برای ۴٬۳۸۶
    نام تکراری). همان قاعدهٔ فایل ورودی اینجا هم به‌کار می‌رود.

    یک درس چند گروه/ترم دارد؛ اولین ردیف نام و واحد را می‌دهد و اگر ردیف
    دیگری نام کامل‌تری داشت همان نگه داشته می‌شود. ظرفیت کلاس از *بیشترین*
    جمعیت استفاده می‌کند تا کلاسی که یک گروه ۵۵ نفره داشته با ۲۵ ساخته نشود.
    """
    specs: dict[str, dict] = {}
    for row in rows:
        code = course_code(row.course_group)
        if not code:
            continue
        name = normalise(row.course_name)
        units = to_int(row.units_total, 0) or 0
        if not name or not 1 <= units <= 6:
            continue
        spec = specs.get(code)
        department = normalise(row.dept_name) or normalise(row.faculty_name)
        if spec is None:
            specs[code] = {
                "name": name,
                "units": units,
                "units_practical": max(0, min(6, to_int(row.units_practical, 0) or 0)),
                "department": department,
                "faculty": normalise(row.faculty_name),
            }
        elif len(name) > len(spec["name"]):
            spec["name"] = name
    return specs


def _room_specs(rows: list[GolestanOffering]) -> dict[str, dict]:
    """مکان‌هایی که در `schedule_and_room` آمده‌اند → ظرفیت برآوردی.

    متن مکان با همان تابع `room_of` فایل ورودی تجزیه می‌شود تا دو مسیر کد
    یکسانی برای یک کلاس بسازند. اگر متن هیچ جلسهٔ شناسایی‌شدنی نداشت
    (مثلاً «—» یا خالی)، کلاسی ساخته نمی‌شود.
    """
    specs: dict[str, dict] = {}
    for row in rows:
        faculty_name = normalise(row.faculty_name)
        for place in places_of(row.schedule_and_room):
            code, name, kind = room_of(place, faculty_name)
            if not code:
                continue
            population = max(1, to_int(row.enrolled, 0) or to_int(row.capacity, 0) or 1)
            spec = specs.setdefault(
                code,
                {"name": name, "kind": kind, "max_population": 0, "faculty": faculty_name},
            )
            spec["max_population"] = max(spec["max_population"], population)
            if len(name) > len(spec["name"]):
                spec["name"] = name
    return specs


def plan_catalog(
    rows: list[GolestanOffering],
    courses: list[Course],
    rooms: list[Classroom],
) -> CatalogPlan:
    """تفاوت کاتالوگ فعلی و گزارش ۱۲۴۸ را حساب می‌کند (بدون نوشتن)."""
    plan = CatalogPlan()
    by_code = {course.code: course for course in courses}
    room_by_code = {room.code: room for room in rooms}

    for code, spec in _course_specs(rows).items():
        existing = by_code.get(code)
        if existing is None:
            plan.courses_created.append(
                PlannedCourse(
                    code=code,
                    name=spec["name"],
                    units=spec["units"],
                    units_practical=spec["units_practical"],
                    department=spec["department"],
                    faculty=spec["faculty"],
                )
            )
            continue
        changes: dict[str, object] = {}
        # نام و گروه آموزشی ممکن است اصلاح شده باشند؛ واحد کاتالوگ است و
        # باید با گزارش جاری هم‌خوان بماند.
        if spec["name"] and existing.name != spec["name"]:
            changes["name"] = spec["name"]
        if spec["units"] and existing.units != spec["units"]:
            changes["units"] = spec["units"]
        if existing.units_practical != spec["units_practical"]:
            changes["units_practical"] = spec["units_practical"]
        if spec["department"] and existing.department != spec["department"]:
            changes["department"] = spec["department"]
        # دانشکدهٔ درس‌های موجود عمداً بازنویسی نمی‌شود: فایل ورودی/مدیر آموزش
        # آن را آگاهانه تعیین کرده و تغییر گروهیِ آن می‌تواند نمای گروه‌ها و
        # دسترسی‌ها را جابه‌جا کند. دانشکده فقط برای درس تازه ست می‌شود.
        if changes:
            plan.courses_updated.append(
                PlannedCourse(
                    code=code,
                    name=spec["name"] or existing.name,
                    units=spec["units"] or existing.units,
                    units_practical=spec["units_practical"],
                    department=spec["department"] or existing.department,
                    faculty=spec["faculty"],
                    existing=existing,
                    changes=changes,
                )
            )
        else:
            plan.courses_unchanged += 1

    for code, spec in _room_specs(rows).items():
        is_hall = any(word in spec["name"] for word in ("سالن", "آمفی"))
        floor = HALL_FLOOR if is_hall else ROOM_FLOOR
        capacity = max(floor, spec["max_population"] + DEFAULT_CAPACITY_HEADROOM)
        existing = room_by_code.get(code)
        if existing is None:
            plan.rooms_created.append(
                PlannedRoom(
                    code=code,
                    name=spec["name"] or code,
                    kind=spec["kind"],
                    capacity=capacity,
                    faculty=spec["faculty"],
                )
            )
            continue
        changes = {}
        # فقط ظرفیت و (اگر خالی بود) نام و نوع تکمیل می‌شود؛ نوع دستیِ
        # مدیر آموزش بازنویسی نمی‌شود چون ممکن است آگاهانه تغییر کرده باشد.
        if capacity > existing.capacity:
            changes["capacity"] = capacity
        if not existing.name and spec["name"]:
            changes["name"] = spec["name"]
        if changes:
            plan.rooms_updated.append(
                PlannedRoom(
                    code=code,
                    name=spec["name"] or existing.name,
                    kind=spec["kind"],
                    capacity=capacity,
                    faculty=spec["faculty"],
                    existing=existing,
                    changes=changes,
                )
            )
        else:
            plan.rooms_unchanged += 1

    return plan


@dataclass
class CatalogResult:
    courses_created: int = 0
    courses_updated: int = 0
    rooms_created: int = 0
    rooms_updated: int = 0
    conflicts: list[str] = field(default_factory=list)
    created_courses: list[str] = field(default_factory=list)
    created_rooms: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "courses_created": self.courses_created,
            "courses_updated": self.courses_updated,
            "rooms_created": self.rooms_created,
            "rooms_updated": self.rooms_updated,
            "conflicts": len(self.conflicts),
            "created_courses": self.created_courses[:20],
            "created_rooms": self.created_rooms[:20],
        }


async def apply_catalog(session: AsyncSession, plan: CatalogPlan) -> CatalogResult:
    """برنامهٔ کاتالوگ را با یک commit می‌نویسد.

    دانشکده‌های تازه یک بار ساخته و flush می‌شوند؛ سپس همهٔ دروس/کلاس‌ها
    افزوده می‌شوند و تنها یک `commit` اجرا می‌شود.
    """
    result = CatalogResult(conflicts=list(plan.conflicts))
    faculties = (await session.execute(select(Faculty))).scalars().all()
    index = FacultyIndex(list(faculties))
    for item in (*plan.courses_created, *plan.courses_updated):
        index.get(item.faculty)
    for item in (*plan.rooms_created, *plan.rooms_updated):
        index.get(item.faculty)
    if index.created:
        session.add_all(index.created)
        await session.flush()

    def faculty_id(name: str) -> int | None:
        faculty = index.get(name)
        return faculty.id if faculty is not None else None

    for item in plan.courses_created:
        session.add(
            Course(
                code=item.code,
                name=item.name,
                units=item.units,
                units_practical=item.units_practical,
                required_room_type="normal",
                min_population=1,
                max_population=80,
                department=item.department,
                faculty_id=faculty_id(item.faculty),
            )
        )
        result.courses_created += 1
        result.created_courses.append(f"{item.code} — {item.name}")

    for item in plan.courses_updated:
        if item.existing is None:
            continue
        changes = dict(item.changes)
        faculty_name = changes.pop("_faculty", None)
        if faculty_name:
            resolved = faculty_id(str(faculty_name))
            if resolved is not None:
                changes["faculty_id"] = resolved
        for field_name, value in changes.items():
            setattr(item.existing, field_name, value)
        session.add(item.existing)
        result.courses_updated += 1

    for item in plan.rooms_created:
        session.add(
            Classroom(
                code=item.code,
                name=item.name,
                building="",
                faculty_id=faculty_id(item.faculty),
                capacity=item.capacity,
                type=item.kind,
                is_active=True,
            )
        )
        result.rooms_created += 1
        result.created_rooms.append(f"{item.code} — {item.name}")

    for item in plan.rooms_updated:
        if item.existing is None:
            continue
        for field_name, value in item.changes.items():
            setattr(item.existing, field_name, value)
        session.add(item.existing)
        result.rooms_updated += 1

    await session.commit()
    return result
