from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Course, Program, StudentGroup
from app.models.auth import CohortCourse, Role, User
from app.services.auth import require_role, scope_faculty
from app.services.autoteacher import assign_teachers
from app.services.sections_from_cohorts import generate_sections

router = APIRouter(prefix="/expert", tags=["Expert"])


class CohortCourseRow(BaseModel):
    group_id: int
    course_id: int
    population: int = Field(ge=1, le=2000)


class CohortCourseBulk(BaseModel):
    project_id: int
    program_id: int
    rows: list[CohortCourseRow]


@router.put("/cohort-courses")
async def set_cohort_courses(
    payload: CohortCourseBulk,
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, payload.program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    scope_faculty(user, program.faculty_id)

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
                population=row.population,
            )
        )
    await session.commit()
    return {"ok": True, "count": len(payload.rows)}


@router.get("/cohort-courses")
async def list_cohort_courses(
    project_id: int,
    program_id: int,
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    scope_faculty(user, program.faculty_id)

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
    return [
        {
            "group_id": link.group_id,
            "course_id": link.course_id,
            "course_name": courses[link.course_id].name if link.course_id in courses else "",
            "units": courses[link.course_id].units if link.course_id in courses else 0,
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
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    """از دروس انتخاب‌شدهٔ هر گروه، بخش‌های درسی می‌سازد."""
    if payload.program_id is not None:
        program = await session.get(Program, payload.program_id)
        if program is None:
            raise HTTPException(404, "program not found")
        scope_faculty(user, program.faculty_id)
    created = await generate_sections(
        session, payload.project_id, payload.program_id, payload.replace
    )
    return {"created": created}


@router.post("/teachers:assign")
async def assign_teachers_endpoint(
    payload: GenerateRequest,
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    """به بخش‌های بدون استاد، استاد واجد شرط تخصیص می‌دهد (کمکی، نه بهینه)."""
    assigned = await assign_teachers(session, payload.project_id)
    return {"assigned": assigned}
