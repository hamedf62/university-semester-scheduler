from dataclasses import replace
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Project, ProjectTeacher, Section, SolverRun, Teacher, TeacherAvailability
from app.models.auth import CohortCourse, Role
from app.schemas.catalog import ProjectTeacherBulk, ProjectTeacherRead
from app.schemas.policy import HARD_CONSTRAINTS, PlanningPolicy
from app.solver.goals import DEFAULT_ORDER
from app.services.auth import DATA_ENTRY_ROLES, require_role

router = APIRouter(prefix="/projects", tags=["Projects"])

planner = require_role(Role.SCHEDULER)
#: اساتید هر ترم را کارشناسان/مدیر آموزش هم تعیین می‌کنند.
_term_teachers = require_role(*DATA_ENTRY_ROLES)


class ProjectWrite(BaseModel):
    name: str
    term_id: int
    faculty_id: Optional[int] = None
    description: str = ""
    is_active: bool = True


async def require_active_project(session: AsyncSession, project_id: int) -> Project:
    """پروژه‌های آرشیوشده غیرقابل تغییرند؛ فقط پروژهٔ فعال مجاز به ویرایش است."""
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    if not project.is_active:
        raise HTTPException(
            403,
            "این پروژه آرشیو شده و غیرقابل تغییر است؛ تغییرات فقط روی پروژهٔ فعال مجاز است.",
        )
    return project


@router.get("", response_model=List[Project])
async def list_projects(session: AsyncSession = Depends(get_session)):
    return list(
        (
            await session.execute(
                select(Project).order_by(Project.is_active.desc(), Project.id.desc())
            )
        )
        .scalars()
        .all()
    )


@router.post("", response_model=Project, status_code=201, dependencies=[Depends(planner)])
async def create_project(payload: ProjectWrite, session: AsyncSession = Depends(get_session)):
    # فقط یک پروژه می‌تواند فعال باشد؛ ساخت پروژهٔ فعال جدید بقیه را آرشیو می‌کند.
    if payload.is_active:
        await session.execute(update(Project).values(is_active=False))
    project = Project(**payload.model_dump())
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.post("/{project_id}/activate", response_model=Project, dependencies=[Depends(planner)])
async def activate_project(project_id: int, session: AsyncSession = Depends(get_session)):
    """پروژهٔ انتخاب‌شده را فعال و تمام پروژه‌های دیگر را آرشیو می‌کند."""
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    await session.execute(update(Project).values(is_active=False))
    project.is_active = True
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("/{project_id}", response_model=Project)
async def read_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.get("/{project_id}/policy", dependencies=[Depends(planner)])
async def get_policy(project: Project = Depends(read_project)):
    return {
        'policy': PlanningPolicy.model_validate_json(project.policy_json),
        'hard_constraints': HARD_CONSTRAINTS,
        'available_goals': DEFAULT_ORDER,
    }


@router.put("/{project_id}/policy", dependencies=[Depends(planner)])
async def put_policy(payload: PlanningPolicy, project: Project = Depends(read_project),
                     session: AsyncSession = Depends(get_session)):
    if not project.is_active:
        raise HTTPException(
            403,
            "این پروژه آرشیو شده و غیرقابل تغییر است؛ تغییرات فقط روی پروژهٔ فعال مجاز است.",
        )
    project.policy_json = payload.model_dump_json()
    await session.commit()
    return payload


@router.delete("/{project_id}", status_code=204, dependencies=[Depends(planner)])
async def delete_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    await session.delete(project)
    await session.commit()


@router.get("/{project_id}/teachers", response_model=List[ProjectTeacherRead])
async def project_teachers(project_id: int, session: AsyncSession = Depends(get_session)):
    """اساتید انتخاب‌شده برای این ترم با وضعیت ساعت حضور و تعداد گروه درس."""
    rows = (
        await session.execute(
            select(ProjectTeacher, Teacher)
            .join(Teacher, Teacher.id == ProjectTeacher.teacher_id)
            .where(ProjectTeacher.project_id == project_id)
            .order_by(Teacher.last_name, Teacher.first_name)
        )
    ).all()
    windows = dict(
        (
            await session.execute(
                select(TeacherAvailability.teacher_id, func.count())
                .where(TeacherAvailability.project_id == project_id)
                .group_by(TeacherAvailability.teacher_id)
            )
        ).all()
    )
    sections = dict(
        (
            await session.execute(
                select(Section.teacher_id, func.count())
                .where(Section.project_id == project_id)
                .group_by(Section.teacher_id)
            )
        ).all()
    )
    return [
        ProjectTeacherRead(
            **{
                "id": teacher.id,
                "first_name": teacher.first_name,
                "last_name": teacher.last_name,
                "name": teacher.name,
                "code": teacher.code,
                "national_code": teacher.national_code,
                "faculty_id": teacher.faculty_id,
                "max_sessions_per_week": teacher.max_sessions_per_week,
                "is_active": teacher.is_active,
            },
            windows=int(windows.get(teacher.id, 0)),
            sections=int(sections.get(teacher.id, 0)),
            max_sessions_override=link.max_sessions_per_week,
        )
        for link, teacher in rows
    ]


@router.post(
    "/{project_id}/teachers", status_code=201, dependencies=[Depends(_term_teachers)]
)
async def add_project_teachers(
    project_id: int,
    payload: ProjectTeacherBulk,
    session: AsyncSession = Depends(get_session),
):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "پروژه پیدا نشد.")
    teacher_ids = set(payload.teacher_ids)
    found = set(
        (
            await session.execute(select(Teacher.id).where(Teacher.id.in_(teacher_ids)))
        )
        .scalars()
        .all()
    )
    missing = teacher_ids - found
    if missing:
        raise HTTPException(422, f"اساتید یافت نشد: {sorted(missing)}")
    existing = {
        link.teacher_id
        for link in (
            await session.execute(
                select(ProjectTeacher).where(ProjectTeacher.project_id == project_id)
            )
        )
        .scalars()
        .all()
    }
    added = 0
    for teacher_id in sorted(found - existing):
        session.add(
            ProjectTeacher(
                project_id=project_id,
                teacher_id=teacher_id,
                max_sessions_per_week=payload.max_sessions_per_week,
            )
        )
        added += 1
    await session.commit()
    return {"added": added, "total": len(existing) + added}


@router.delete(
    "/{project_id}/teachers/{teacher_id}",
    status_code=204,
    dependencies=[Depends(_term_teachers)],
)
async def remove_project_teacher(
    project_id: int, teacher_id: int, session: AsyncSession = Depends(get_session)
):
    used = (
        await session.execute(
            select(func.count())
            .select_from(Section)
            .where(Section.project_id == project_id, Section.teacher_id == teacher_id)
        )
    ).scalar_one()
    if used:
        raise HTTPException(
            409,
            f"این استاد {used} گروه درس در این ترم دارد؛ ابتدا استاد آن گروه‌ها را تغییر دهید.",
        )
    await session.execute(
        delete(ProjectTeacher).where(
            ProjectTeacher.project_id == project_id, ProjectTeacher.teacher_id == teacher_id
        )
    )
    await session.execute(
        delete(TeacherAvailability).where(
            TeacherAvailability.project_id == project_id,
            TeacherAvailability.teacher_id == teacher_id,
        )
    )
    await session.commit()


@router.get("/{project_id}/readiness")
async def project_readiness(project_id: int, session: AsyncSession = Depends(get_session)):
    """شمارنده‌های آمادگی ترم برای نشان‌دادن گام‌های ناقص در رابط کاربری."""
    from app.services.progress import term_progress
    await read_project(project_id, session)
    totals = (await term_progress(session, project_id))["totals"]
    teachers = totals["teachers"]
    with_hours = totals["with_availability"]
    sections_total = (
        await session.execute(
            select(func.count()).select_from(Section).where(Section.project_id == project_id)
        )
    ).scalar_one()
    sections_without_teacher = (
        await session.execute(
            select(func.count())
            .select_from(Section)
            .where(Section.project_id == project_id, Section.teacher_id.is_(None))
        )
    ).scalar_one()
    cohorts_total = (
        await session.execute(
            select(func.count())
            .select_from(CohortCourse)
            .where(CohortCourse.project_id == project_id)
        )
    ).scalar_one()
    cohorts_without_teacher = (
        await session.execute(
            select(func.count())
            .select_from(CohortCourse)
            .where(CohortCourse.project_id == project_id, CohortCourse.teacher_id.is_(None))
        )
    ).scalar_one()
    return {
        "teachers": teachers,
        "teachers_with_hours": with_hours,
        "cohort_courses": cohorts_total,
        "cohort_courses_without_teacher": cohorts_without_teacher,
        "sections": sections_total,
        "sections_without_teacher": sections_without_teacher,
    }


@router.get("/{project_id}/precheck")
async def project_precheck(project_id: int, session: AsyncSession = Depends(get_session)):
    from app.services.instance_builder import build_instance
    from app.solver.validate import validate

    project = await read_project(project_id, session)
    policy = PlanningPolicy.model_validate_json(project.policy_json)
    instance = replace(await build_instance(session, project_id),
                       max_sessions_per_day_per_section=policy.max_sessions_per_day_per_section)
    problems = validate(instance)
    problems.sort(key=lambda p: (p.severity != "blocking", -p.count))
    return [
        {
            "severity": p.severity,
            "code": p.code,
            "message": p.message,
            "section_id": p.section_id,
            "count": p.count,
        }
        for p in problems
    ]


@router.get("/{project_id}/latest-run")
async def latest_run(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(SolverRun)
        .where(SolverRun.project_id == project_id, SolverRun.status == "completed")
        .order_by(SolverRun.id.desc())
        .limit(1)
    )
    run: Optional[SolverRun] = (await session.execute(stmt)).scalars().first()
    if run is None:
        return None
    import json

    return {
        "run_id": run.run_id,
        "finished_at": run.finished_at,
        "metrics": json.loads(run.metrics_json or "{}"),
    }