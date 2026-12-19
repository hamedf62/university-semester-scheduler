"""مدیریت داده‌های وابسته به ترم: کلاس‌ها، جمعیت گروه‌ها و دروس اساتید.

کلاس و گروه ورودی سراسری‌اند؛ این‌جا فقط «وضعیت همین ترم» ثبت می‌شود تا
تابستان/ترم بعد داده‌های پایه دست‌نخورده بمانند.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import (
    Classroom,
    Course,
    Project,
    ProjectCohort,
    ProjectRoomState,
    Program,
    StudentGroup,
    Teacher,
    TeacherCourse,
)
from app.models.auth import Role, User
from app.schemas.policy import PlanningPolicy
from app.services.auth import DATA_ENTRY_ROLES, require_role
from app.services.cohorts import needs_merge
from app.services.sections_from_cohorts import small_cohorts_report

router = APIRouter(prefix="/terms", tags=["Term data"])
staff = require_role(*DATA_ENTRY_ROLES)


async def _project(session: AsyncSession, project_id: int) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "ترم انتخاب‌شده پیدا نشد.")
    return project


class RoomStateIn(BaseModel):
    is_active: bool = True
    note: str = ""


class CohortIn(BaseModel):
    group_id: int
    population: int = Field(ge=1, le=2000)
    note: str = ""


class CohortBulk(BaseModel):
    rows: list[CohortIn]


class TeacherCoursesBulk(BaseModel):
    teacher_ids: list[int]


@router.get("/{project_id}/rooms")
async def term_rooms(project_id: int, session: AsyncSession = Depends(get_session)):
    """کلاس‌ها با ظرفیت سراسری و وضعیت فعال/غیرفعال در این ترم."""
    await _project(session, project_id)
    rooms = list((await session.execute(select(Classroom).order_by(Classroom.name))).scalars().all())
    states = {
        row.classroom_id: row
        for row in (
            await session.execute(
                select(ProjectRoomState).where(ProjectRoomState.project_id == project_id)
            )
        ).scalars().all()
    }
    return [
        {
            "id": room.id,
            "name": room.name,
            "code": room.code,
            "capacity": room.capacity,
            "type": room.type.value if hasattr(room.type, "value") else str(room.type),
            "faculty_id": room.faculty_id,
            "is_active": room.is_active,
            "in_term_active": (
                room.is_active and (room.id not in states or states[room.id].is_active)
            ),
            "note": states[room.id].note if room.id in states else "",
        }
        for room in rooms
    ]


@router.put("/{project_id}/rooms/{room_id}", status_code=204)
async def set_room_state(
    project_id: int,
    room_id: int,
    payload: RoomStateIn,
    user: User = Depends(require_role(Role.SCHEDULER, Role.EDUCATION_ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    """فعال/غیرفعال کردن یک کلاس فقط برای همین ترم."""
    await _project(session, project_id)
    if await session.get(Classroom, room_id) is None:
        raise HTTPException(404, "کلاس پیدا نشد.")
    state = await session.get(ProjectRoomState, (project_id, room_id))
    if state is None:
        state = ProjectRoomState(project_id=project_id, classroom_id=room_id)
    state.is_active = payload.is_active
    state.note = payload.note[:200]
    session.add(state)
    await session.commit()


@router.get("/{project_id}/cohorts")
async def term_cohorts(project_id: int, session: AsyncSession = Depends(get_session)):
    """گروه‌های ورودی با جمعیت پیش‌فرض و جمعیت اعلامی همین ترم."""
    project = await _project(session, project_id)
    policy = (
        PlanningPolicy.model_validate_json(project.policy_json)
        if project.policy_json
        else PlanningPolicy()
    )
    min_pop = policy.min_cohort_population
    groups = list(
        (await session.execute(select(StudentGroup).order_by(StudentGroup.name))).scalars().all()
    )
    programs = {p.id: p for p in (await session.execute(select(Program))).scalars().all()}
    overrides = {
        row.group_id: row
        for row in (
            await session.execute(
                select(ProjectCohort).where(ProjectCohort.project_id == project_id)
            )
        ).scalars().all()
    }
    return [
        {
            "id": group.id,
            "name": group.name,
            "code": group.code,
            "program_id": group.program_id,
            "program": programs[group.program_id].name if group.program_id in programs else "",
            "entry_year": group.entry_year,
            "current_semester": group.current_semester,
            "default_population": group.population,
            "population": overrides[group.id].population
            if group.id in overrides
            else group.population,
            "is_overridden": group.id in overrides,
            "needs_merge": needs_merge(
                overrides[group.id].population if group.id in overrides else group.population,
                min_pop,
            ),
            "merge_threshold": min_pop,
            "note": overrides[group.id].note if group.id in overrides else "",
        }
        for group in groups
    ]


@router.get("/{project_id}/cohorts/merge-candidates")
async def cohort_merge_candidates(
    project_id: int,
    min_population: int | None = None,
    session: AsyncSession = Depends(get_session),
):
    """فهرست گروه‌های ورودی زیر حد نصاب (پیش‌فرض ۱۰ نفر) نیازمند تلفیق در همین ترم."""
    await _project(session, project_id)
    return await small_cohorts_report(session, project_id, min_population=min_population)


@router.put("/{project_id}/cohorts", status_code=204)
async def set_cohorts(
    project_id: int,
    payload: CohortBulk,
    user: User = Depends(staff),
    session: AsyncSession = Depends(get_session),
):
    """جمعیت گروه‌ها را برای این ترم ثبت می‌کند (جایگزین مقادیر قبلی همان گروه‌ها)."""
    await _project(session, project_id)
    if payload.rows:
        await session.execute(
            delete(ProjectCohort).where(
                ProjectCohort.project_id == project_id,
                ProjectCohort.group_id.in_([row.group_id for row in payload.rows]),
            )
        )
    for row in payload.rows:
        if await session.get(StudentGroup, row.group_id) is None:
            raise HTTPException(422, f"گروه ورودی #{row.group_id} پیدا نشد.")
        session.add(
            ProjectCohort(
                project_id=project_id,
                group_id=row.group_id,
                population=row.population,
                note=row.note[:200],
            )
        )
    await session.commit()


@router.put("/{project_id}/courses/{course_id}/teachers", status_code=204)
async def set_course_teachers(
    project_id: int,
    course_id: int,
    payload: TeacherCoursesBulk,
    user: User = Depends(staff),
    session: AsyncSession = Depends(get_session),
):
    """دروس اساتید را از سمت «درس» می‌چیند: چه کسانی این درس را می‌توانند بدهند."""
    await _project(session, project_id)
    if await session.get(Course, course_id) is None:
        raise HTTPException(404, "درس پیدا نشد.")
    teacher_ids = set(payload.teacher_ids)
    if teacher_ids:
        found = set(
            (
                await session.execute(select(Teacher.id).where(Teacher.id.in_(teacher_ids)))
            )
            .scalars()
            .all()
        )
        missing = teacher_ids - found
        if missing:
            raise HTTPException(422, f"اساتید #{', #'.join(map(str, sorted(missing)))} پیدا نشدند.")
    await session.execute(
        delete(TeacherCourse).where(
            TeacherCourse.project_id == project_id, TeacherCourse.course_id == course_id
        )
    )
    for teacher_id in teacher_ids:
        session.add(
            TeacherCourse(project_id=project_id, teacher_id=teacher_id, course_id=course_id)
        )
    await session.commit()


@router.post("/{project_id}/courses/copy")
async def copy_teacher_courses(
    project_id: int,
    from_project_id: int,
    user: User = Depends(staff),
    session: AsyncSession = Depends(get_session),
):
    """دروس اعلامی ترم قبل را برای این ترم کپی می‌کند (بازبینی لازم است)."""
    await _project(session, project_id)
    if project_id == from_project_id:
        raise HTTPException(422, "مبدأ و مقصد یکی است.")
    rows = list(
        (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == from_project_id)
            )
        ).scalars().all()
    )
    existing = set(
        (
            await session.execute(
                select(TeacherCourse.teacher_id, TeacherCourse.course_id).where(
                    TeacherCourse.project_id == project_id
                )
            )
        ).all()
    )
    copied = 0
    for row in rows:
        if (row.teacher_id, row.course_id) in existing:
            continue
        session.add(
            TeacherCourse(
                project_id=project_id, teacher_id=row.teacher_id, course_id=row.course_id
            )
        )
        copied += 1
    await session.commit()
    return {"copied": copied, "from_project_id": from_project_id}