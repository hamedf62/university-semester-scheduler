"""سنجش آمادگی داده‌های یک ترم برای برنامه‌ریزی.

مدیر آموزش باید ببیند هر کارشناس گروه تا کجا داده وارد کرده است؛ بدون
حضور استاد و دروس اعلامیِ همان ترم، خروجی برنامه‌ریزی بی‌معناست. این ماژول
تنها می‌خواند و چیزی نمی‌نویسد.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import (
    Classroom,
    CohortCourse,
    Project,
    ProjectCohort,
    ProjectRoomState,
    ProjectTeacher,
    Program,
    Section,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
)
from app.models.auth import User
from app.services.teacher_identity import is_temporary_code

NO_DEPARTMENT = "بدون گروه"


@dataclass
class TeacherProgress:
    id: int
    name: str
    code: str | None
    national_code: str | None
    department: str
    faculty_id: int | None
    is_active: bool
    has_availability: bool
    courses: int
    sections: int
    in_term: bool

    @property
    def done(self) -> bool:
        return self.has_availability and self.courses > 0

    @property
    def issues(self) -> list[str]:
        problems = []
        if not self.has_availability:
            problems.append("برنامهٔ حضور ثبت نشده")
        if self.courses == 0:
            problems.append("درسی اعلام نشده")
        if not self.national_code:
            problems.append("کد ملی ندارد")
        if not self.code or is_temporary_code(self.code):
            problems.append("شمارهٔ استادی گلستان ندارد")
        return problems


@dataclass
class DepartmentProgress:
    department: str
    teachers: int = 0
    with_availability: int = 0
    with_courses: int = 0
    complete: int = 0
    experts: list[str] = field(default_factory=list)

    @property
    def percent(self) -> float:
        if not self.teachers:
            return 0.0
        return round(100.0 * self.complete / self.teachers, 1)


async def term_progress(
    session: AsyncSession, project_id: int, *, department: str | None = None
) -> dict:
    project = await session.get(Project, project_id)
    if project is None:
        raise ValueError("ترم انتخاب‌شده پیدا نشد.")

    teachers = list(
        (await session.execute(select(Teacher).order_by(Teacher.last_name, Teacher.first_name)))
        .scalars()
        .all()
    )
    if department is not None:
        teachers = [t for t in teachers if (t.department or NO_DEPARTMENT) == department]

    teacher_ids = {t.id for t in teachers}
    available = set(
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
    course_counts = dict(
        (
            await session.execute(
                select(TeacherCourse.teacher_id, func.count())
                .where(TeacherCourse.project_id == project_id)
                .group_by(TeacherCourse.teacher_id)
            )
        ).all()
    )
    section_counts = dict(
        (
            await session.execute(
                select(CohortCourse.teacher_id, func.count())
                .where(CohortCourse.project_id == project_id)
                .where(CohortCourse.teacher_id.is_not(None))
                .group_by(CohortCourse.teacher_id)
            )
        ).all()
    )
    in_term = set(
        (
            await session.execute(
                select(ProjectTeacher.teacher_id).where(ProjectTeacher.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )

    teaching = set((await session.execute(select(Section.teacher_id).where(
        Section.project_id == project_id, Section.is_schedulable.is_(True),
        Section.teacher_id.is_not(None),
    ))).scalars()) | set(section_counts)
    teacher_ids &= teaching | {t.id for t in teachers if t.is_active and t.id in in_term}
    rows: list[TeacherProgress] = [
        TeacherProgress(
            id=t.id,
            name=t.name,
            code=t.code,
            national_code=t.national_code,
            department=t.department or NO_DEPARTMENT,
            faculty_id=t.faculty_id,
            is_active=t.is_active,
            has_availability=t.id in available,
            courses=course_counts.get(t.id, 0),
            sections=section_counts.get(t.id, 0),
            in_term=t.id in in_term,
        )
        for t in teachers
    ]
    rows = [r for r in rows if r.id in teacher_ids]

    experts_by_department: dict[str, list[str]] = defaultdict(list)
    for user in (
        await session.execute(
            select(User).where(User.department != "").where(User.is_active.is_(True))
        )
    ).scalars().all():
        experts_by_department[user.department].append(user.display_name or user.username)

    departments: dict[str, DepartmentProgress] = {}
    for row in rows:
        bucket = departments.setdefault(
            row.department,
            DepartmentProgress(
                department=row.department, experts=experts_by_department.get(row.department, [])
            ),
        )
        bucket.teachers += 1
        bucket.with_availability += int(row.has_availability)
        bucket.with_courses += int(row.courses > 0)
        bucket.complete += int(row.done)

    rooms = list((await session.execute(select(Classroom))).scalars().all())
    disabled_rooms = set(
        (
            await session.execute(
                select(ProjectRoomState.classroom_id)
                .where(ProjectRoomState.project_id == project_id)
                .where(ProjectRoomState.is_active.is_(False))
            )
        )
        .scalars()
        .all()
    )
    groups = list((await session.execute(select(StudentGroup))).scalars().all())
    programs = list((await session.execute(select(Program))).scalars().all())
    if department is not None:
        faculty_ids = {t.faculty_id for t in teachers}
        rooms = [r for r in rooms if r.faculty_id in faculty_ids]
        program_ids = {p.id for p in programs if p.faculty_id in faculty_ids}
        group_ids = {g.id for g in groups if g.program_id in program_ids}
    else:
        group_ids = {g.id for g in groups}

    term_populations = {
        row.group_id: row.population
        for row in (
            await session.execute(
                select(ProjectCohort).where(ProjectCohort.project_id == project_id)
            )
        ).scalars().all()
    }
    cohort_rows = (
        (
            await session.execute(
                select(CohortCourse).where(CohortCourse.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    sections = (
        (
            await session.execute(
                select(Section)
                .where(Section.project_id == project_id)
                .where(Section.is_schedulable.is_(True))
            )
        )
        .scalars()
        .all()
    )
    sections_missing_teacher = [s for s in sections if s.teacher_id is None]
    cohort_missing_teacher = sum(1 for row in cohort_rows if row.teacher_id is None)

    done = sum(int(r.done) for r in rows)
    percent = round(100.0 * done / len(rows), 1) if rows else 0.0

    blockers: list[str] = []
    no_availability = [r for r in rows if r.id in teaching and not r.has_availability]
    no_courses = [r for r in rows if r.id in teaching and r.courses == 0]
    if no_availability:
        names = "، ".join(r.name for r in no_availability[:4])
        blockers.append(
            f"{len(no_availability)} استاد برنامهٔ حضور ندارند"
            + (f" (مثلاً {names})" if names else "")
            + "."
        )
    if no_courses:
        names = "، ".join(r.name for r in no_courses[:4])
        blockers.append(
            f"{len(no_courses)} استاد دروس ترم را اعلام نکرده‌اند"
            + (f" (مثلاً {names})" if names else "")
            + "."
        )
    if not rooms:
        blockers.append("هیچ کلاس فعالی برای این ترم تعریف نشده است.")
    elif len(disabled_rooms) >= len(rooms):
        blockers.append("همهٔ کلاس‌ها برای این ترم غیرفعال شده‌اند.")
    if not sections:
        blockers.append("هنوز هیچ درس یا گروه درسی قابل برنامه‌ریزی برای این ترم تولید نشده است.")
    elif department is None:
        from app.services.instance_builder import build_instance
        from app.solver.validate import validate, BLOCKING
        instance = await build_instance(session, project_id)
        blockers.extend(problem.message for problem in validate(instance) if problem.severity == BLOCKING)
    if sections_missing_teacher:
        blockers.append(f"{len(sections_missing_teacher)} درس این ترم استاد ندارد.")
    if cohort_missing_teacher:
        blockers.append(f"{cohort_missing_teacher} گروه درس استاد ندارد.")
    if not group_ids:
        blockers.append("هیچ گروه ورودی (دانشجویی) تعریف نشده است.")

    return {
        "project_id": project_id,
        "project_name": project.name,
        "department": department,
        "percent": percent,
        "ready": not blockers,
        "totals": {
            "teachers": len(rows),
            "with_availability": sum(int(r.has_availability) for r in rows),
            "with_courses": sum(int(r.courses > 0) for r in rows),
            "complete": done,
            "rooms": len(rooms),
            "rooms_inactive": len(disabled_rooms),
            "groups": len(group_ids),
            "groups_with_population": len(
                [gid for gid in group_ids if term_populations.get(gid, 0) > 0]
            ),
            "cohort_rows": len(cohort_rows),
            "sections": len(sections),
            "sections_missing_teacher": len(sections_missing_teacher),
            "cohort_missing_teacher": cohort_missing_teacher,
        },
        "departments": [
            {
                "department": bucket.department,
                "teachers": bucket.teachers,
                "with_availability": bucket.with_availability,
                "with_courses": bucket.with_courses,
                "complete": bucket.complete,
                "percent": bucket.percent,
                "experts": bucket.experts,
            }
            for bucket in sorted(departments.values(), key=lambda b: b.department)
        ],
        "teachers": [
            {
                "id": r.id,
                "name": r.name,
                "code": r.code,
                "national_code": r.national_code,
                "department": r.department,
                "faculty_id": r.faculty_id,
                "is_active": r.is_active,
                "has_availability": r.has_availability,
                "courses": r.courses,
                "sections": r.sections,
                "in_term": r.in_term,
                "issues": r.issues,
            }
            for r in rows
        ],
        "blockers": blockers,
    }