"""ورود فایل ارائهٔ دروس (خروجی گلستان) و ساخت پروژهٔ برنامه‌ریزی.

فایل نمونه: ۲۱ ستون، هر ردیف یک «گروه درس» با کد `شماره_گروه`.
برنامه‌ریزی از نو انجام می‌شود، پس زمان و مکان فعلی فقط به‌عنوان
«زمان/کلاس فعلی» نگه داشته می‌شوند و نوع کلاس (سایت/آزمایشگاه/سالن)
از همان‌جا استخراج می‌شود.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import (
    Assignment,
    Classroom,
    Course,
    CurriculumEntry,
    Faculty,
    Project,
    Section,
    SolverRun,
    StudentGroup,
    Teacher,
    TeacherCourse,
    Term,
    TimeSlot,
    UnassignedSession,
)
from app.models.enums import RoomType, SemesterType
from app.services.room_kinds import require_assignable_kind
from app.services.teacher_identity import split_full_name
from app.utils.jalali import from_jalali

SLOT_TIMES = [
    ("08:00", "10:00"),
    ("10:00", "12:00"),
    ("12:00", "14:00"),
    ("14:00", "16:00"),
    ("16:00", "18:00"),
    ("18:00", "20:00"),
]
WORK_DAYS = range(6)

DAY_INDEX = {
    "شنبه": 0,
    "يكشنبه": 1,
    "یکشنبه": 1,
    "يك شنبه": 1,
    "یک شنبه": 1,
    "دوشنبه": 2,
    "دو شنبه": 2,
    "سهشنبه": 3,
    "سه شنبه": 3,
    "چهارشنبه": 4,
    "چهار شنبه": 4,
    "پنجشنبه": 5,
    "پنج شنبه": 5,
    "جمعه": 6,
}
DAY_NAMES = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
SPACES = re.compile(r"\s+")
SESSION_RE = re.compile(
    r"درس\((?P<kind>[^)]+)\):\s*(?P<day>.+?)\s*(?P<start>\d{1,2}:\d{2})-(?P<end>\d{1,2}:\d{2})"
    r"\s*(?P<parity>ف|ز)?\s*مکان:\s*(?P<place>.*)$"
)
#: `normalise()` پیش از تطبیق `ك`/`ي` عربی را به `ک`/`ی` فارسی تبدیل می‌کند، پس
#: الگو هم باید با حروف فارسی نوشته شود؛ وگرنه هیچ شمارهٔ کلاسی تطبیق نمی‌خورد و
#: همهٔ کلاس‌ها کد `R-…` می‌گیرند.
CLASS_ROOM_RE = re.compile(r"کلاس(?:\s*شماره)?\s*(?P<num>\d+)\s*-?\s*(?P<building>.*)$")


def normalise(text) -> str:
    if text is None:
        return ""
    value = str(text).translate(PERSIAN_DIGITS)
    value = value.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    return SPACES.sub(" ", value).strip()


def name_key(full_name: str) -> str:
    """کلید تطبیق نام، مستقل از ترتیب واژه‌ها.

    گلستان نام خانوادگی را مقدم می‌آورد («آرام مهدیه») و سامانه «مهدیه آرام»
    ذخیره می‌کند؛ بدون این کلید هیچ استادی تطبیق نمی‌خورد.
    """
    return " ".join(sorted(set(normalise(full_name).split())))


def to_int(value, default: int | None = None) -> int | None:
    if value is None:
        return default
    text = normalise(value).replace(",", "")
    if not text:
        return default
    try:
        return int(float(text.replace("/", ".")))
    except ValueError:
        return default


@dataclass(frozen=True)
class ParsedSession:
    kind: str
    day: int
    start: str
    end: str
    parity: str  # "odd" | "even" | "both"
    location: str
    room_code: str
    room_name: str
    room_type: str


@dataclass
class ParsedSection:
    course_code: str
    section_code: str
    course_name: str
    units: int
    units_practical: int
    capacity: int
    registered: int
    gender: str
    teacher_name: str
    department: str
    sessions: list[ParsedSession] = field(default_factory=list)
    restrictions: str = ""
    note: str = ""


@dataclass
class ParsedWorkbook:
    faculty_name: str
    faculty_code: str
    sections: list[ParsedSection]
    warnings: list[str] = field(default_factory=list)
    skipped: int = 0

    @property
    def departments(self) -> list[str]:
        return sorted({s.department for s in self.sections if s.department})


def room_of(place: str, faculty_name: str) -> tuple[str, str, str]:
    """(کد، نام، نوع) کلاس از متن مکان."""
    location = normalise(place)
    for prefix in (f"دانشکده {faculty_name}", "دانشکده علوم انسانی", "دانشکده فنی و مهندسی"):
        if location.startswith(prefix):
            location = location[len(prefix) :].strip()
    location = re.sub(r"^[-،]\s*", "", location)
    lowered = location.replace(" ", "")

    if "آموزش مجازی" in location or "آنلاین" in location:
        return "ONLINE", "کلاس مجازی (آنلاین)", RoomType.NORMAL.value
    if "سایت" in location or "لابراتوار" in location:
        numbers = re.findall(r"\d+", location)
        code = f"LAB-{numbers[0]}" if numbers else "LAB-LANG"
        if "ارشد" in location:
            code = "LAB-PG"
        return code, location or "سایت", RoomType.COMPUTER_SITE.value
    if "کلینیک" in location or "آزمایشگاه" in location:
        return "CLINIC", location, RoomType.LAB.value
    if "ژیمناستیک" in location or "تنیس" in location or "سالن ورزش" in location:
        code = "GYM" if "ژیمناستیک" in location else "PING"
        return code, location, RoomType.WORKSHOP.value
    if "آمفی" in location or "امفی" in lowered:
        return "AMPHI", "آمفی‌تئاتر دانشکده", RoomType.NORMAL.value
    if "طراوت" in location:
        return "HALL-T", "سالن طراوت", RoomType.NORMAL.value
    if "دفاع" in location:
        return "DEF", "اتاق دفاع", RoomType.NORMAL.value
    if "سالن مطالعه" in location:
        return "READ-5", "جنب سالن مطالعه (طبقه پنجم)", RoomType.NORMAL.value

    match = CLASS_ROOM_RE.search(location)
    if match:
        number = match.group("num")
        building = match.group("building").strip(" -")
        is_engineering = "فنی" in building
        code = f"{'E' if is_engineering else 'H'}-{number}"
        label = f"کلاس {number}"
        if building:
            label += f" ({building})"
        return code, label, RoomType.NORMAL.value

    slug = re.sub(r"[^0-9A-Za-zآ-ی]+", "-", location).strip("-")[:24]
    return f"R-{slug or 'X'}", location or "کلاس", RoomType.NORMAL.value



def places_of(text: str) -> list[str]:
    """مکان هر جلسه از متن «زمان و مکان» گزارش ۱۲۴۸/فایل گلستان.

    چند جلسه با «، درس(...)» از هم جدا می‌شوند؛ همان الگوی `SESSION_RE`
    استفاده می‌شود که فایل ورودی را تجزیه می‌کند تا کد کلاس در هر دو مسیر
    یکسان باشد.
    """
    places: list[str] = []
    for chunk in re.split(r"[،,]\s*(?=درس\()", normalise(text)):
        found = SESSION_RE.match(chunk.strip())
        if found:
            places.append(normalise(found.group("place")))
    return places


def parse_workbook(source: str | io.BytesIO) -> ParsedWorkbook:
    import openpyxl

    workbook = openpyxl.load_workbook(source, data_only=True, read_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    all_rows = list(sheet.iter_rows(min_row=1, values_only=True))
    header = [normalise(c) for c in (all_rows[0] if all_rows else [])]
    has_17_cols = len(header) <= 17 or (len(header) > 14 and "توضیح" in header[14])
    rows = all_rows[1:]

    faculty_name = ""
    faculty_code = ""
    sections: list[ParsedSection] = []
    warnings: list[str] = []
    skipped = 0
    last: ParsedSection | None = None

    def _parse_session_chunks(text: str, section_obj: ParsedSection, f_name: str) -> None:
        for chunk in re.split(r"[،,]\s*(?=درس\()", normalise(text)):
            found = SESSION_RE.match(chunk.strip())
            if not found:
                continue
            day_name = found.group("day").strip(" ،")
            day = DAY_INDEX.get(day_name.replace("  ", " "))
            if day is None:
                for key, value in DAY_INDEX.items():
                    if key in day_name:
                        day = value
                        break
            if day is None or day > 5:
                continue
            code, name, kind = room_of(found.group("place"), f_name)
            parity = {"ف": "odd", "ز": "even"}.get(found.group("parity") or "", "both")
            section_obj.sessions.append(
                ParsedSession(
                    kind=found.group("kind"),
                    day=day,
                    start=found.group("start").zfill(5),
                    end=found.group("end").zfill(5),
                    parity=parity,
                    location=normalise(found.group("place")),
                    room_code=code,
                    room_name=name,
                    room_type=kind,
                )
            )

    for index, row in enumerate(rows, start=2):
        row = list(row) + [None] * max(0, 21 - len(row))
        raw_code = normalise(row[4])
        note_col = row[14] if has_17_cols else row[20]
        restriction = "" if has_17_cols else normalise(row[15])

        if not raw_code:
            if last is not None:
                if restriction and restriction not in ("ندارد", "-"):
                    last.restrictions = (last.restrictions + "؛ " + restriction).strip("؛ ")
                cont_sched = normalise(row[13])
                if cont_sched:
                    _parse_session_chunks(cont_sched, last, faculty_name)
                cont_teacher = normalise(row[12])
                if (
                    cont_teacher
                    and cont_teacher not in ("", "-", "اساتید گروه آموزشی")
                    and cont_teacher != last.teacher_name
                ):
                    extra_t = f"استاد دیگر: {cont_teacher}"
                    if extra_t not in last.note:
                        last.note = (last.note + " | " + extra_t).strip(" |")
                cont_note = normalise(note_col)
                if cont_note and cont_note not in last.note:
                    last.note = (last.note + " | " + cont_note).strip(" |")
            continue

        faculty_name = faculty_name or normalise(row[1])
        faculty_code = faculty_code or normalise(row[0])

        match = re.match(r"^(?P<course>\d+)[_-]?(?P<section>.*)$", raw_code)
        if not match:
            warnings.append(f"ردیف {index}: کد درس نامعتبر «{raw_code}» نادیده گرفته شد.")
            skipped += 1
            last = None
            continue

        units = to_int(row[6], 0) or 0
        if not 1 <= units <= 6:
            warnings.append(
                f"ردیف {index}: تعداد واحد «{normalise(row[6])}» خارج از بازهٔ ۱ تا ۶ است؛ ردیف رد شد."
            )
            skipped += 1
            last = None
            continue

        department = normalise(row[3])
        teacher = normalise(row[12])
        if teacher in ("", "-", "اساتید گروه آموزشی", "اساتيد گروه آموزشي"):
            teacher = ""

        parsed = ParsedSection(
            course_code=match.group("course"),
            section_code=normalise(match.group("section")) or "01",
            course_name=normalise(row[5]),
            units=units,
            units_practical=max(0, min(6, to_int(row[7], 0) or 0)),
            capacity=to_int(row[8], 0) or 0,
            registered=to_int(row[9], 0) or 0,
            gender=normalise(row[11]),
            teacher_name=teacher,
            department=department,
            restrictions="" if restriction in ("ندارد", "-") else restriction,
            note=normalise(note_col),
        )

        _parse_session_chunks(row[13], parsed, faculty_name)

        sections.append(parsed)
        last = parsed

    if not sections:
        raise ValueError("هیچ ردیف درسی معتبری در فایل پیدا نشد.")

    return ParsedWorkbook(
        faculty_name=faculty_name or "دانشکده علوم انسانی",
        faculty_code=faculty_code or "18",
        sections=sections,
        warnings=warnings,
        skipped=skipped,
    )


@dataclass
class ImportResult:
    project_id: int
    project_name: str
    term_code: str
    faculty: str
    departments: int
    courses: int
    sections: int
    teachers: int
    rooms: int
    warnings: list[str]


def _slot_for(start: str, end: str) -> int | None:
    for ordinal, (slot_start, slot_end) in enumerate(SLOT_TIMES):
        if slot_start == start:
            return ordinal
    return None


def resolve_teacher_codes(
    workbook: ParsedWorkbook, group_codes: dict[str, set[str]] | None
) -> dict[str, Counter[str]]:
    """رأی هر نام استاد به شماره‌های استادی، از گزارش ۱۲۴۸ گلستان.

    فایل ارائه گزارش ۱۱۳۱ فقط نام استاد را دارد و در هم‌نامی نمی‌شود حدس زد.
    گزارش ۱۲۴۸ هر گروه درس را با شمارهٔ استادی می‌دهد، پس برای هر نام،
    شماره‌هایی که واقعاً در گروه‌های همان نام تدریس می‌کنند جمع می‌شود.
    """
    votes: dict[str, Counter[str]] = {}
    if not group_codes:
        return votes
    for section in workbook.sections:
        if not section.teacher_name:
            continue
        key = f"{section.course_code}_{section.section_code}"
        found = group_codes.get(key)
        if not found:
            continue
        votes.setdefault(name_key(section.teacher_name), Counter()).update(found)
    return votes


async def import_workbook(
    session: AsyncSession,
    workbook: ParsedWorkbook,
    *,
    project_name: str | None = None,
    term_code: str = "1405-1",
    replace: bool = True,
    group_codes: dict[str, set[str]] | None = None,
) -> ImportResult:
    warnings = list(workbook.warnings)
    # هم‌نام‌ها تنها با شمارهٔ استادی قابل تفکیک‌اند؛ رأی گزارش ۱۲۴۸ بدون آن
    # نام مبهم عمداً بی‌استاد می‌ماند تا حدسی ثبت نشود.
    teacher_votes = resolve_teacher_codes(workbook, group_codes)
    # Validate before the first commit (especially before replacing sections).
    kinds = {meeting.room_type for section in workbook.sections for meeting in section.sessions}
    for kind in sorted(kinds | {'normal'}):
        await require_assignable_kind(session, kind)

    faculty = (
        await session.execute(select(Faculty).where(Faculty.code == "HUM-YAZD"))
    ).scalars().first()
    if faculty is None:
        faculty = Faculty(name=workbook.faculty_name, code="HUM-YAZD")
        session.add(faculty)
        await session.commit()
        await session.refresh(faculty)

    term = (await session.execute(select(Term).where(Term.code == term_code))).scalars().first()
    if term is None:
        year, _, semester = term_code.partition("-")
        start = from_jalali(f"{year}/07/01")
        end = from_jalali(f"{year}/11/20")
        term = Term(
            code=term_code,
            year=int(year or 1405),
            semester=SemesterType.FIRST if semester in ("", "1") else SemesterType.SECOND,
            start_date=start,
            end_date=end,
            total_weeks=16,
            is_active=True,
        )
        session.add(term)
        await session.commit()
        await session.refresh(term)

    existing_slots = {
        (slot.day_of_week, slot.ordinal): slot
        for slot in (await session.execute(select(TimeSlot))).scalars().all()
    }
    created_slots = False
    for day in WORK_DAYS:
        for ordinal, (start, end) in enumerate(SLOT_TIMES):
            if (day, ordinal) not in existing_slots:
                slot = TimeSlot(
                    day_of_week=day, ordinal=ordinal, start_time=start, end_time=end, weight=4
                )
                session.add(slot)
                existing_slots[(day, ordinal)] = slot
                created_slots = True
    if created_slots:
        await session.commit()

    # ── کلاس‌ها ────────────────────────────────────────────────────────────
    # ظرفیت هر کلاس از بیشترین جمعیتِ کلاس‌هایی که واقعاً در آن تشکیل شده
    # برآورد می‌شود. اگر فقط اولین بخش مبنا باشد، کلاسی که یک درس ۵۵ نفره
    # داشته با ظرفیت ۲۵ ساخته می‌شود و precheck آن درس را مسدود می‌کند.
    room_specs: dict[str, dict] = {}
    for section in workbook.sections:
        population = max(1, section.registered)
        for parsed in section.sessions:
            spec = room_specs.setdefault(
                parsed.room_code,
                {
                    "name": parsed.room_name,
                    "type": parsed.room_type,
                    "max_population": 0,
                },
            )
            spec["max_population"] = max(spec["max_population"], population)

    rooms: dict[str, Classroom] = {}
    for code, spec in room_specs.items():
        is_hall = any(word in spec["name"] for word in ("سالن", "آمفی"))
        floor = 80 if is_hall else 20
        rooms[code] = Classroom(
            name=spec["name"],
            code=code,
            building="دانشکده علوم انسانی",
            faculty_id=faculty.id,
            capacity=max(floor, spec["max_population"] + 5),
            type=spec["type"],
            is_active=True,
        )
    existing_rooms = {
        room.code: room for room in (await session.execute(select(Classroom))).scalars().all()
    }
    for code, room in rooms.items():
        if code in existing_rooms:
            continue
        session.add(room)
    await session.commit()
    rooms = {
        room.code: room for room in (await session.execute(select(Classroom))).scalars().all()
    }

    # ── استادان ────────────────────────────────────────────────────────────
    # کلید تطبیق، مجموعهٔ مرتب‌شدهٔ واژه‌های نام است نه ترتیب آن: فایل گلستان
    # نام خانوادگی را مقدم می‌آورد («آرام مهدیه») ولی رکورد استادِ سامانه
    # «مهدیه آرام» ذخیره می‌شود؛ کلید مستقیم، هیچ استادی را تطبیق نمی‌داد و
    # همهٔ گروه‌های درس بی‌استاد وارد می‌شدند.
    names = sorted({s.teacher_name for s in workbook.sections if s.teacher_name})
    by_key: dict[str, list[Teacher]] = {}
    for teacher in (await session.execute(select(Teacher))).scalars().all():
        by_key.setdefault(
            name_key(teacher.name or f"{teacher.first_name} {teacher.last_name}"), []
        ).append(teacher)
    for name in names:
        if name_key(name) in by_key:
            continue
        first, last = split_full_name(name)
        session.add(
            Teacher(
                first_name=first,
                last_name=last,
                name=f"{first} {last}".strip(),
                # شمارهٔ استادیِ واقعی در فایل گلستان نیست؛ عدد ساختگی نمی‌سازیم و
                # مدیر آموزش آن را در صفحهٔ اساتید تکمیل می‌کند.
                code=None,
                national_code=None,
                faculty_id=faculty.id,
                max_sessions_per_week=40,
                is_active=True,
            )
        )
    await session.commit()
    by_key.clear()
    for teacher in (await session.execute(select(Teacher))).scalars().all():
        by_key.setdefault(
            name_key(teacher.name or f"{teacher.first_name} {teacher.last_name}"), []
        ).append(teacher)
    # هم‌نام‌ها با «شمارهٔ استادی» تفکیک می‌شوند؛ کلید بدون شماره تنها وقتی
    # یک رکورد دارد قابل اعتماد است. رأیِ گروه درس در گزارش ۱۲۴۸ ملاک است و
    # اگر آن گروه رأی روشنی نداشته باشد، کل رأی‌های همان نام بررسی می‌شود.
    ambiguous: set[str] = {key for key, rows in by_key.items() if len(rows) > 1}
    section_teacher: dict[str, int | None] = {}
    for section in workbook.sections:
        if not section.teacher_name:
            continue
        key = name_key(section.teacher_name)
        candidates = by_key.get(key, [])
        if not candidates:
            continue
        chosen = candidates[0]
        if key in ambiguous:
            group = f"{section.course_code}_{section.section_code}"
            codes = (group_codes or {}).get(group) or set()
            # دقیقاً یک تطبیق لازم است؛ اگر فهرست همان گروه هر دو هم‌نام را
            # داشت، انتخاب «اولین» حدس بی‌پشتوانه است.
            matches = [row for row in candidates if row.code in codes]
            chosen = matches[0] if len(matches) == 1 else None  # type: ignore[assignment]
            if chosen is None:
                overall = teacher_votes.get(key)
                if overall:
                    top = overall.most_common()
                    if len(top) == 1 or top[0][1] > top[1][1]:
                        matches = [row for row in candidates if row.code == top[0][0]]
                        chosen = matches[0] if len(matches) == 1 else None
            if chosen is None:
                continue
        section_teacher[f"{section.course_code}_{section.section_code}"] = chosen.id
    for key in sorted(ambiguous):
        total = sum(1 for s in workbook.sections if s.teacher_name and name_key(s.teacher_name) == key)
        resolved = sum(
            1
            for s in workbook.sections
            if s.teacher_name
            and name_key(s.teacher_name) == key
            and f"{s.course_code}_{s.section_code}" in section_teacher
        )
        if resolved < total:
            warnings.append(
                f"«{by_key[key][0].name}» {len(by_key[key])} رکورد هم‌نام دارد و "
                f"{total - resolved} گروه درس با شمارهٔ استادی گلستان تفکیک نشد؛ "
                "دستی تعیین شود."
            )

    # ── درس‌ها ─────────────────────────────────────────────────────────────
    courses: dict[str, Course] = {}
    for section in workbook.sections:
        if section.course_code in courses:
            continue
        room_types = {s.room_type for s in section.sessions}
        course_room = (
            room_types.pop() if len(room_types) == 1 else 'normal'
        )
        courses[section.course_code] = Course(
            code=section.course_code,
            name=section.course_name,
            units=section.units,
            units_practical=section.units_practical,
            required_room_type=course_room,
            min_population=1,
            max_population=max(80, section.capacity or section.registered or 1),
            department=section.department,
            faculty_id=faculty.id,
        )
    existing_courses = {
        course.code: course for course in (await session.execute(select(Course))).scalars().all()
    }
    for code, course in courses.items():
        if code in existing_courses:
            continue
        session.add(course)
    await session.commit()
    courses = {
        course.code: course for course in (await session.execute(select(Course))).scalars().all()
    }

    # ── پروژه ──────────────────────────────────────────────────────────────
    name = project_name or f"برنامهٔ نیمسال {term_code} — {workbook.faculty_name}"
    project = (
        await session.execute(
            select(Project).where(Project.name == name, Project.term_id == term.id)
        )
    ).scalars().first()
    if project is None:
        project = Project(
            name=name,
            term_id=term.id,
            description=(
                f"ورود آزمایشی از فایل ارائهٔ دروس: {len(workbook.sections)} گروه درس، "
                f"{len(workbook.departments)} گروه آموزشی."
            ),
            is_active=True,
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)

    if replace:
        run_ids = [
            row
            for row in (
                await session.execute(
                    select(SolverRun.run_id).where(SolverRun.project_id == project.id)
                )
            ).scalars().all()
        ]
        if run_ids:
            await session.execute(delete(Assignment).where(Assignment.run_id.in_(run_ids)))
            await session.execute(
                delete(UnassignedSession).where(UnassignedSession.run_id.in_(run_ids))
            )
            await session.execute(delete(SolverRun).where(SolverRun.run_id.in_(run_ids)))
        await session.execute(delete(Section).where(Section.project_id == project.id))
        await session.commit()

    created = 0
    seen: set[str] = set()
    for parsed in workbook.sections:
        key = f"{parsed.course_code}_{parsed.section_code}"
        if key in seen:
            warnings.append(f"گروه درس تکراری «{key}» فقط یک بار وارد شد.")
            continue
        seen.add(key)
        course = courses[parsed.course_code]
        teacher_id = section_teacher.get(key)
        if teacher_id is None and parsed.teacher_name:
            unique = by_key.get(name_key(parsed.teacher_name), [])
            teacher_id = unique[0].id if len(unique) == 1 else None
        room_type = None
        session_rooms = {s.room_type for s in parsed.sessions}
        if len(session_rooms) == 1 and RoomType.NORMAL.value not in session_rooms:
            room_type = session_rooms.pop()

        current = ""
        if parsed.sessions:
            first = parsed.sessions[0]
            parity = {"odd": "ف", "even": "ز", "both": ""}[first.parity]
            current = (
                f"{DAY_NAMES[first.day]} {first.start}-{first.end}"
                f"{(' ' + parity) if parity else ''} — {first.room_name}"
            )

        notes = []
        if current:
            notes.append(f"زمان فعلی: {current}")
        if parsed.restrictions:
            notes.append(f"محدودیت اخذ: {parsed.restrictions[:180]}")
        if parsed.gender and parsed.gender != "مختلط":
            notes.append(f"جنسیت: {parsed.gender}")
        if parsed.registered == 0:
            notes.append("بدون ثبت‌نام در زمان استخراج")
        if not parsed.teacher_name:
            notes.append("استاد در فایل تعیین نشده")
        if parsed.note:
            notes.append(parsed.note)

        is_non_class = any(
            word in normalise(parsed.course_name)
            for word in ("پایان نامه", "رساله", "کارآموزی", "کارورزی", "امتحان جامع")
        )
        session.add(
            Section(
                project_id=project.id,
                course_id=course.id,
                teacher_id=teacher_id,
                code=parsed.section_code,
                population=max(1, parsed.registered),
                meetings_override=parsed.units,
                required_room_type=room_type,
                is_schedulable=not is_non_class,
                notes=" | ".join(notes)[:900],
            )
        )
        created += 1

    await session.commit()

    links = []
    for parsed in workbook.sections:
        if not parsed.teacher_name:
            continue
        tid = section_teacher.get(f"{parsed.course_code}_{parsed.section_code}")
        course = courses.get(parsed.course_code)
        if tid and course:
            links.append((tid, course.id))
    existing_links = {
        (row.teacher_id, row.course_id)
        for row in (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == project.id)
            )
        ).scalars().all()
    }
    for teacher_id, course_id in sorted(set(links)):
        if (teacher_id, course_id) in existing_links:
            continue
        session.add(
            TeacherCourse(
                project_id=project.id, teacher_id=teacher_id, course_id=course_id
            )
        )
    await session.commit()

    return ImportResult(
        project_id=project.id,
        project_name=project.name,
        term_code=term_code,
        faculty=faculty.name,
        departments=len(workbook.departments),
        courses=len(courses),
        sections=created,
        teachers=len(names),
        rooms=len(rooms),
        warnings=warnings,
    )