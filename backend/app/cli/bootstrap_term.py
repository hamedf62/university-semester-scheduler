"""آماده‌سازی داده‌های یک ترم برای برنامه‌ریزی.

بسیاری از دانشکده‌ها ابتدا فهرست دروس و اساتید را از گلستان وارد می‌کنند و
بعد باید همین داده‌ها را «ترم‌محور» کنند: گروه آموزشی هر استاد، رشته و
ورودی‌ها، جمعیت هر گروه و برنامهٔ حضور. این فرمان همان کار را یک‌باره و
تکرارپذیر انجام می‌دهد؛ به‌طور پیش‌فرض فقط گزارش می‌دهد و با `--apply`
می‌نویسد.

    python -m app.cli.bootstrap_term --project-id 1
    python -m app.cli.bootstrap_term --project-id 1 --apply
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import engine, init_db
from app.models import (
    Course,
    Faculty,
    Program,
    Project,
    ProjectCohort,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
)
from app.models.enums import Degree
from app.services.migrations import ensure_schema

#: ورودی‌هایی که برای هر رشته ساخته می‌شود (ورودی‌های رایج دانشکده).
ENTRY_YEARS = (1402, 1403, 1404)
#: میانگین تعداد درس هر دانشجو در یک نیمسال؛ برای تخمین جمعیت از حجم دروس.
COURSES_PER_STUDENT = 6
#: سهم ورودی‌ها از کل دانشجویان رشته.
ENTRY_SHARES = (0.40, 0.35, 0.25)
#: روزهایی که هر استاد در دسترس نیست (یکی در گردش) تا برنامه یکنواخت نشود.
OPEN_DAYS = (0, 1, 2, 3, 4, 5)
#: دروسی که جلسهٔ کلاسی ندارند و نباید در برنامهٔ هفتگی بیایند.
NON_CLASS_WORDS = ("پایان‌نامه", "پایان نامه", "کارآموزی", "کارورزی")


@dataclass
class BootstrapPlan:
    departments: dict[int, str] = field(default_factory=dict)
    departments_filled: int = 0
    programs: list[tuple[str, str]] = field(default_factory=list)
    groups: list[tuple[str, str, int, int]] = field(default_factory=list)
    availability: dict[int, list[int]] = field(default_factory=dict)
    missing_links: list[tuple[int, int]] = field(default_factory=list)
    missing_section_teachers: int = 0
    section_capacity: dict[str, int] = field(default_factory=dict)
    marked_non_schedulable: int = 0


async def build_plan(session: AsyncSession, project_id: int) -> BootstrapPlan:
    plan = BootstrapPlan()
    project = await session.get(Project, project_id)
    if project is None:
        raise SystemExit("ترم انتخاب‌شده پیدا نشد.")

    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teachers = list((await session.execute(select(Teacher))).scalars().all())
    links = list(
        (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    sections = list(
        (
            await session.execute(
                select(Section).where(Section.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )

    # ۱) گروه آموزشی هر استاد از درس‌هایی که تدریس می‌کند
    votes: dict[int, Counter] = defaultdict(Counter)
    for link in links:
        course = courses.get(link.course_id)
        if course is not None and course.department:
            votes[link.teacher_id][course.department] += 1
    for section in sections:
        if section.teacher_id is None:
            continue
        course = courses.get(section.course_id)
        if course is not None and course.department:
            votes[section.teacher_id][course.department] += 1

    for teacher in teachers:
        if teacher.department:
            plan.departments[teacher.id] = teacher.department
            continue
        if votes.get(teacher.id):
            plan.departments[teacher.id] = votes[teacher.id].most_common(1)[0][0]
            plan.departments_filled += 1

    # ۲) رشته برای هر گروه آموزشی + ورودی‌ها با جمعیت تخمینی
    existing_programs = {
        p.name: p for p in (await session.execute(select(Program))).scalars().all()
    }
    capacity: dict[str, int] = defaultdict(int)
    for section in sections:
        course = courses.get(section.course_id)
        if course is not None and course.department:
            capacity[course.department] += section.population

    for index, department in enumerate(sorted(capacity), start=1):
        plan.section_capacity[department] = capacity[department]
        code = f"D{index:02d}"
        if department not in existing_programs:
            plan.programs.append((department, code))
        students = max(30, min(240, round(capacity[department] / COURSES_PER_STUDENT)))
        for year, share in zip(ENTRY_YEARS, ENTRY_SHARES):
            plan.groups.append(
                (
                    department,
                    f"{code}-{year % 100:02d}",
                    year,
                    max(5, round(students * share)),
                )
            )

    # ۳) برنامهٔ حضور برای استادانی که هنوز ثبت نکرده‌اند
    declared = set(
        (
            await session.execute(
                select(TeacherAvailability.teacher_id)
                .where(TeacherAvailability.project_id == project_id)
                .distinct()
            )
        )
        .scalars()
        .all()
    )
    for teacher in teachers:
        if teacher.id in declared:
            continue
        off_day = OPEN_DAYS[teacher.id % len(OPEN_DAYS)]
        plan.availability[teacher.id] = [day for day in OPEN_DAYS if day != off_day]

    # ۴) پایان‌نامه/کارآموزی/کارورزی جلسهٔ هفتگی ندارد و در برنامه‌ریزی نمی‌آید
    for section in sections:
        course = courses.get(section.course_id)
        if course is None or not section.is_schedulable:
            continue
        if any(word in course.name for word in NON_CLASS_WORDS):
            section.is_schedulable = False
            session.add(section)
            plan.marked_non_schedulable += 1
            continue

    # ۵) هر درسی که استاد در این ترم تدریس می‌کند باید در فهرست دروس او باشد
    declared_links = {(link.teacher_id, link.course_id) for link in links}
    for section in sections:
        if section.teacher_id is None:
            plan.missing_section_teachers += 1
            continue
        key = (section.teacher_id, section.course_id)
        if key not in declared_links and key not in plan.missing_links:
            plan.missing_links.append(key)
    return plan


async def apply_plan(session: AsyncSession, project_id: int, plan: BootstrapPlan) -> dict:
    """نوشتن خروجی طرح؛ تنها چیزی که کم است اضافه می‌شود."""
    stats = {
        "departments": 0,
        "programs": 0,
        "groups": 0,
        "cohorts": 0,
        "availability": 0,
        "links": 0,
        "section_groups": 0,
    }

    teachers = {t.id: t for t in (await session.execute(select(Teacher))).scalars().all()}
    for teacher_id, department in plan.departments.items():
        teacher = teachers.get(teacher_id)
        if teacher is not None and not teacher.department:
            teacher.department = department
            session.add(teacher)
            stats["departments"] += 1

    faculty_id = (await session.execute(select(Faculty.id))).scalars().first()

    programs = {p.name: p for p in (await session.execute(select(Program))).scalars().all()}
    for name, code in plan.programs:
        program = Program(name=name, code=code, faculty_id=faculty_id or 1, degree=Degree.BACHELOR)
        session.add(program)
        await session.flush()
        programs[name] = program
        stats["programs"] += 1

    groups = {g.code: g for g in (await session.execute(select(StudentGroup))).scalars().all()}
    for department, code, year, population in plan.groups:
        if code in groups:
            continue
        program = programs.get(department)
        if program is None:
            continue
        group = StudentGroup(
            name=f"{department} — ورودی {year}",
            code=code,
            program_id=program.id,
            entry_year=year,
            entry_semester=1 if year % 2 == 0 else 2,
            current_semester=min(12, max(1, (1405 - year) * 2 + 1)),
            population=population,
        )
        session.add(group)
        await session.flush()
        groups[code] = group
        stats["groups"] += 1

    existing_cohorts = {
        row.group_id
        for row in (
            await session.execute(
                select(ProjectCohort).where(ProjectCohort.project_id == project_id)
            )
        ).scalars().all()
    }
    for department, code, year, population in plan.groups:
        group = groups.get(code)
        if group is None or group.id in existing_cohorts:
            continue
        session.add(
            ProjectCohort(
                project_id=project_id,
                group_id=group.id,
                population=group.population,
                note="تخمین اولیه از حجم دروس ترم",
            )
        )
        stats["cohorts"] += 1

    for teacher_id, days in plan.availability.items():
        for day in days:
            session.add(
                TeacherAvailability(
                    project_id=project_id,
                    teacher_id=teacher_id,
                    day_of_week=day,
                    start_ordinal=0,
                    end_ordinal=5,
                )
            )
            stats["availability"] += 1

    for teacher_id, course_id in plan.missing_links:
        session.add(
            TeacherCourse(
                project_id=project_id, teacher_id=teacher_id, course_id=course_id
            )
        )
        stats["links"] += 1

    # ۵) هر درس به ورودی همان رشته وصل می‌شود تا تعارض دانشجویان دیده شود
    sections = list(
        (
            await session.execute(select(Section).where(Section.project_id == project_id))
        )
        .scalars()
        .all()
    )
    links_by_section = {
        row.section_id
        for row in (await session.execute(select(SectionGroup))).scalars().all()
    }
    groups_by_code = groups
    program_department = {p.id: p.name for p in programs.values()}
    group_pool: dict[str, list[StudentGroup]] = defaultdict(list)
    for group in groups_by_code.values():
        department = program_department.get(group.program_id)
        if department:
            group_pool[department].append(group)
    for pool in group_pool.values():
        pool.sort(key=lambda g: g.entry_year)

    per_course = Counter()
    for section in sorted(sections, key=lambda s: s.id):
        if section.id in links_by_section:
            continue
        course = (
            await session.get(Course, section.course_id)
            if section.course_id
            else None
        )
        department = course.department if course is not None else None
        pool = group_pool.get(department or "", [])
        if not pool:
            continue
        key = (department, section.course_id)
        index = per_course[key] % len(pool)
        per_course[key] += 1
        session.add(SectionGroup(section_id=section.id, group_id=pool[index].id))
        stats["section_groups"] += 1

    await session.commit()
    return stats


def _print_plan(plan: BootstrapPlan) -> None:
    print(f"گروه آموزشی استادان تکمیل‌شدنی: {plan.departments_filled}")
    print(f"رشتهٔ جدید: {len(plan.programs)}")
    print(f"ورودی جدید: {len(plan.groups)}")
    total = sum(row[3] for row in plan.groups)
    print(f"جمعیت برآوردی ورودی‌ها: {total}")
    print(f"استاد بدون برنامهٔ حضور: {len(plan.availability)}")
    print(f"پیوند استاد‑درس گم‌شده: {len(plan.missing_links)}")
    print(f"درس بدون استاد: {plan.missing_section_teachers}")
    print(f"درس بدون جلسهٔ کلاسی (خارج از برنامه): {plan.marked_non_schedulable}")


async def main(project_id: int, apply: bool) -> None:
    await init_db()
    await ensure_schema(engine)
    from app.db import _session_factory

    async with _session_factory() as session:
        plan = await build_plan(session, project_id)
        _print_plan(plan)
        if not apply:
            print("پیش‌نمایش بود؛ برای نوشتن --apply بدهید.")
            return
        stats = await apply_plan(session, project_id, plan)
        print("نوشته شد:", stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="آماده‌سازی داده‌های ترم")
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.project_id, args.apply))