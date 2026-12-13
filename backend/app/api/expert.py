from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Course, Program, StudentGroup, Teacher, TeacherCourse
from app.models.auth import CohortCourse, Role, TermCourse, User
from app.services.auth import DATA_ENTRY_ROLES, require_role, scope_program
from app.services.autoteacher import assign_teachers
from app.services.sections_from_cohorts import generate_sections

router = APIRouter(prefix="/expert", tags=["Expert"])

#: ورود داده‌های آموزشی: کارشناس گروه، مدیر آموزش و مدیر برنامه‌ریزی.
_DATA_ENTRY = DATA_ENTRY_ROLES


class CohortCourseRow(BaseModel):
    group_id: int
    course_id: int
    #: استاد همان درس برای همان گروه — الزامی.
    teacher_id: int
    population: int = Field(ge=1, le=2000)


class CohortCourseBulk(BaseModel):
    project_id: int
    program_id: int
    rows: list[CohortCourseRow]


@router.put("/cohort-courses")
async def set_cohort_courses(
    payload: CohortCourseBulk,
    user: User = Depends(require_role(*_DATA_ENTRY)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, payload.program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    await scope_program(session, user, program.id)

    group_ids = {row.group_id for row in payload.rows}
    if group_ids:
        groups = {
            g.id: g
            for g in (
                await session.execute(
                    select(StudentGroup).where(StudentGroup.id.in_(group_ids))
                )
            ).scalars().all()
        }
        for group_id in group_ids:
            if group_id not in groups or groups[group_id].program_id != payload.program_id:
                raise HTTPException(422, f"گروه {group_id} به این رشته تعلق ندارد")

    await _validate_rows(session, payload.project_id, payload.rows)
    await _validate_offered(session, payload.project_id, payload.rows)

    if group_ids:
        await session.execute(
            delete(CohortCourse).where(
                CohortCourse.project_id == payload.project_id,
                CohortCourse.group_id.in_(group_ids),
            )
        )

    for row in payload.rows:
        session.add(
            CohortCourse(
                project_id=payload.project_id,
                group_id=row.group_id,
                course_id=row.course_id,
                teacher_id=row.teacher_id,
                population=row.population,
            )
        )
    await session.commit()
    return {"ok": True, "count": len(payload.rows)}


async def _validate_rows(
    session: AsyncSession, project_id: int, rows: list[CohortCourseRow]
) -> None:
    """همهٔ ردیف‌ها یک‌جا اعتبارسنجی می‌شوند تا پیام خطا فهرست کامل بدهد."""
    if not rows:
        return
    teacher_ids = {row.teacher_id for row in rows}
    teachers = {
        t.id: t
        for t in (
            await session.execute(select(Teacher).where(Teacher.id.in_(teacher_ids)))
        ).scalars().all()
    }
    courses = {
        c.id: c
        for c in (
            await session.execute(
                select(Course).where(Course.id.in_({row.course_id for row in rows}))
            )
        ).scalars().all()
    }
    capable = {
        (link.teacher_id, link.course_id)
        for link in (
            await session.execute(
                select(TeacherCourse)
                .where(TeacherCourse.project_id == project_id)
                .where(TeacherCourse.teacher_id.in_(teacher_ids))
            )
        ).scalars().all()
    }

    problems: list[str] = []
    for row in rows:
        teacher = teachers.get(row.teacher_id)
        course = courses.get(row.course_id)
        if teacher is None:
            problems.append(f"استاد #{row.teacher_id} ثبت نشده است")
        elif not teacher.is_active:
            problems.append(f"استاد «{teacher.name}» غیرفعال است")
        elif course is None:
            problems.append(f"درس #{row.course_id} ثبت نشده است")
        elif (row.teacher_id, row.course_id) not in capable:
            title = course.name if course else f"#{row.course_id}"
            problems.append(f"«{teacher.name}» برای درس «{title}» تعریف نشده است")
    if problems:
        head = "؛ ".join(problems[:5])
        more = f" و {len(problems) - 5} مورد دیگر" if len(problems) > 5 else ""
        raise HTTPException(
            422,
            f"استاد هر درس باید از قبل در صفحهٔ اساتید برای آن درس تعریف شده باشد: {head}{more}",
        )


async def _validate_offered(
    session: AsyncSession, project_id: int, rows: list[CohortCourseRow]
) -> None:
    """اگر برای ترم دروس قابل ارائه انتخاب شده، فقط همان‌ها پذیرفته می‌شوند."""
    offered = set(
        (await session.execute(select(TermCourse.course_id).where(TermCourse.project_id == project_id)))
        .scalars()
        .all()
    )
    if not offered:
        return
    bad = sorted({row.course_id for row in rows} - offered)
    if bad:
        raise HTTPException(
            422, f"درس‌های #{', #'.join(map(str, bad))} در فهرست دروس قابل ارائهٔ این ترم نیستند."
        )


@router.get("/cohort-courses")
async def list_cohort_courses(
    project_id: int,
    program_id: int,
    user: User = Depends(require_role(*_DATA_ENTRY)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    await scope_program(session, user, program.id)

    rows = (
        await session.execute(select(CohortCourse).where(CohortCourse.project_id == project_id))
    ).scalars().all()
    group_ids = set(
        (
            await session.execute(
                select(StudentGroup.id).where(StudentGroup.program_id == program_id)
            )
        )
        .scalars()
        .all()
    )
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teachers = {
        t.id: t for t in (await session.execute(select(Teacher))).scalars().all()
    }
    return [
        {
            "group_id": link.group_id,
            "course_id": link.course_id,
            "course_name": courses[link.course_id].name if link.course_id in courses else "",
            "units": courses[link.course_id].units if link.course_id in courses else 0,
            "teacher_id": link.teacher_id,
            "teacher_name": teachers[link.teacher_id].name
            if link.teacher_id in teachers
            else "",
            "population": link.population,
        }
        for link in rows
        if link.group_id in group_ids
    ]


class GenerateRequest(BaseModel):
    project_id: int
    program_id: int | None = None
    replace: bool = False


@router.post("/sections:generate")
async def generate_sections_endpoint(
    payload: GenerateRequest,
    user: User = Depends(require_role(*_DATA_ENTRY)),
    session: AsyncSession = Depends(get_session),
):
    """از دروس انتخاب‌شدهٔ هر گروه، بخش‌های درسی می‌سازد."""
    if user.role != Role.SCHEDULER and (payload.program_id is None or payload.replace):
        raise HTTPException(403, "تولید گروه‌ها به رشتهٔ کاربر محدود است؛ جایگزینی سراسری فقط برای مدیر سامانه مجاز است.")
    if payload.program_id is not None:
        program = await session.get(Program, payload.program_id)
        if program is None:
            raise HTTPException(404, "program not found")
        await scope_program(session, user, program.id)
    try:
        created = await generate_sections(
            session, payload.project_id, payload.program_id, payload.replace
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"created": created}


@router.post("/teachers:assign")
async def assign_teachers_endpoint(
    payload: GenerateRequest,
    user: User = Depends(require_role(Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    """برای گروه‌های درسیِ قدیمی که استاد ندارند، استاد واجد شرط می‌گذارد.

    این مسیر «تعمیرکردن» دادهٔ واردشده است، نه جایگزین ثبت استاد؛ بعد از
    اجرا هم فهرست گروه‌های بدون استاد باید خالی شود.
    """
    assigned = await assign_teachers(session, payload.project_id)
    return {"assigned": assigned}