"""پنل مدیریت: کاربران، دروس قابل ارائهٔ هر ترم و برنامهٔ هفتگی نقش‌محور."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Course, CurriculumEntry, Program, Project, Section, SolverRun, Teacher
from app.models.auth import Role, TermCourse, User, UserProgram
from app.services.auth import (
    DEPT_ROLES,
    current_user,
    hash_password,
    require_role,
    scoped_course_ids,
    user_program_ids,
)

router = APIRouter(prefix="/admin", tags=["Admin"])
admin_only = require_role(Role.SCHEDULER)


# ── کاربران (فقط مدیر سامانه) ────────────────────────────────────────────────


class UserAdminRead(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    faculty_id: int | None
    teacher_id: int | None
    teacher_name: str = ""
    program_ids: list[int]
    is_active: bool


class UserWrite(BaseModel):
    username: str | None = None
    password: str | None = None
    display_name: str | None = None
    role: Role | None = None
    faculty_id: int | None = None
    teacher_id: int | None = None
    program_ids: list[int] | None = None
    is_active: bool | None = None


async def _read_user(session: AsyncSession, user: User) -> UserAdminRead:
    programs = list(
        (await session.execute(select(UserProgram.program_id).where(UserProgram.user_id == user.id)))
        .scalars()
        .all()
    )
    teacher = await session.get(Teacher, user.teacher_id) if user.teacher_id else None
    return UserAdminRead(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role.value,
        faculty_id=user.faculty_id,
        teacher_id=user.teacher_id,
        teacher_name=teacher.name if teacher else "",
        program_ids=sorted(programs),
        is_active=user.is_active,
    )


async def _validate_links(session: AsyncSession, teacher_id, program_ids) -> None:
    if teacher_id is not None and await session.get(Teacher, teacher_id) is None:
        raise HTTPException(422, "استاد انتخاب‌شده پیدا نشد.")
    if program_ids:
        found = set(
            (await session.execute(select(Program.id).where(Program.id.in_(program_ids))))
            .scalars()
            .all()
        )
        if found != set(program_ids):
            raise HTTPException(422, "رشتهٔ انتخاب‌شده پیدا نشد.")


async def _set_programs(session: AsyncSession, user_id: int, program_ids: list[int]) -> None:
    await session.execute(delete(UserProgram).where(UserProgram.user_id == user_id))
    for program_id in sorted(set(program_ids)):
        session.add(UserProgram(user_id=user_id, program_id=program_id))


@router.get("/users", response_model=list[UserAdminRead], dependencies=[Depends(admin_only)])
async def list_users(session: AsyncSession = Depends(get_session)):
    users = (await session.execute(select(User).order_by(User.id))).scalars().all()
    return [await _read_user(session, user) for user in users]


@router.post(
    "/users", response_model=UserAdminRead, status_code=201, dependencies=[Depends(admin_only)]
)
async def create_user(payload: UserWrite, session: AsyncSession = Depends(get_session)):
    if not payload.username or not payload.password or not payload.display_name:
        raise HTTPException(422, "نام کاربری، رمز و نام نمایشی الزامی است.")
    if len(payload.password) < 6:
        raise HTTPException(422, "رمز عبور باید دست‌کم ۶ نویسه باشد.")
    exists = (
        await session.execute(select(User).where(User.username == payload.username))
    ).scalars().first()
    if exists:
        raise HTTPException(409, "این نام کاربری قبلاً ثبت شده است.")
    await _validate_links(session, payload.teacher_id, payload.program_ids)
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role=payload.role or Role.DEPARTMENT_EXPERT,
        faculty_id=payload.faculty_id,
        teacher_id=payload.teacher_id,
    )
    session.add(user)
    await session.flush()
    await _set_programs(session, user.id, payload.program_ids or [])
    await session.commit()
    await session.refresh(user)
    return await _read_user(session, user)


@router.put("/users/{user_id}", response_model=UserAdminRead)
async def update_user(
    user_id: int,
    payload: UserWrite,
    admin: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
):
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "کاربر پیدا نشد.")
    fields = payload.model_fields_set
    # مدیر سامانه نباید خودش را از دسترسی بیندازد.
    if user.id == admin.id and (
        payload.is_active is False or (payload.role and payload.role is not Role.SCHEDULER)
    ):
        raise HTTPException(422, "نقش یا فعال‌بودن حساب خودتان را نمی‌توانید تغییر دهید.")
    await _validate_links(session, payload.teacher_id, payload.program_ids)
    if payload.display_name:
        user.display_name = payload.display_name
    if payload.role:
        user.role = payload.role
    if "faculty_id" in fields:
        user.faculty_id = payload.faculty_id
    if "teacher_id" in fields:
        user.teacher_id = payload.teacher_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password:
        if len(payload.password) < 6:
            raise HTTPException(422, "رمز عبور باید دست‌کم ۶ نویسه باشد.")
        user.password_hash = hash_password(payload.password)
    if payload.program_ids is not None:
        await _set_programs(session, user.id, payload.program_ids)
    session.add(user)
    await session.commit()
    return await _read_user(session, user)


# ── دروس قابل ارائهٔ ترم ─────────────────────────────────────────────────────

_OFFERING_ROLES = (Role.SCHEDULER, *DEPT_ROLES)


class OfferingsWrite(BaseModel):
    course_ids: list[int]
    program_id: int | None = None


async def _term(session: AsyncSession, project_id: int) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "ترم انتخاب‌شده پیدا نشد.")
    return project


async def _scope(
    session: AsyncSession, user: User, program_id: int | None
) -> set[int] | None:
    """درس‌های قابل انتخاب کاربر (اختیاری: فقط یک رشته). `None` = همهٔ درس‌ها."""
    programs = await user_program_ids(session, user)
    if program_id is not None:
        if programs is not None and program_id not in programs:
            raise HTTPException(403, "این رشته در دامنهٔ دسترسی شما نیست.")
        return set(
            (
                await session.execute(
                    select(CurriculumEntry.course_id).where(CurriculumEntry.program_id == program_id)
                )
            )
            .scalars()
            .all()
        )
    return await scoped_course_ids(session, user)


@router.get("/terms/{project_id}/offerings")
async def list_offerings(
    project_id: int,
    program_id: int | None = None,
    user: User = Depends(require_role(*_OFFERING_ROLES)),
    session: AsyncSession = Depends(get_session),
):
    """فقط دروس رشته‌های مجاز کاربر، با وضعیت انتخاب‌شدن در این ترم."""
    await _term(session, project_id)
    allowed = await _scope(session, user, program_id)
    stmt = (
        select(Course, CurriculumEntry, Program)
        .join(CurriculumEntry, CurriculumEntry.course_id == Course.id)
        .join(Program, Program.id == CurriculumEntry.program_id)
    )
    if allowed is not None:
        stmt = stmt.where(Course.id.in_(allowed or {0}))
    if program_id is not None:
        stmt = stmt.where(CurriculumEntry.program_id == program_id)
    else:
        programs = await user_program_ids(session, user)
        if programs is not None:
            stmt = stmt.where(CurriculumEntry.program_id.in_(programs or {0}))
    rows = (await session.execute(stmt.order_by(CurriculumEntry.semester_no, Course.code))).all()
    selected = dict((await session.execute(
        select(TermCourse.course_id, TermCourse.required_room_type)
        .where(TermCourse.project_id == project_id)
    )).all())
    return [
        {
            "course_id": course.id,
            "code": course.code,
            "name": course.name,
            "units": course.units,
            "department": course.department,
            "program_id": program.id,
            "program": program.name,
            "semester_no": entry.semester_no,
            "is_required": entry.is_required,
            "selected": course.id in selected,
            "base_room_type": course.required_room_type,
            "required_room_type": selected.get(course.id),
        }
        for course, entry, program in rows
    ]


@router.put("/terms/{project_id}/offerings")
async def set_offerings(
    project_id: int,
    payload: OfferingsWrite,
    user: User = Depends(require_role(*_OFFERING_ROLES)),
    session: AsyncSession = Depends(get_session),
):
    """دروس قابل ارائه را برای این ترم جایگزین می‌کند؛ بیرون از دامنه ⇒ ۴۰۳."""
    await _term(session, project_id)
    allowed = await _scope(session, user, payload.program_id)
    chosen = set(payload.course_ids)
    if allowed is not None and chosen - allowed:
        raise HTTPException(403, "برخی دروس انتخاب‌شده متعلق به رشتهٔ شما نیستند.")
    if chosen:
        found = set(
            (await session.execute(select(Course.id).where(Course.id.in_(chosen)))).scalars().all()
        )
        if found != chosen:
            raise HTTPException(422, "درس انتخاب‌شده پیدا نشد.")

    # فقط انتخاب‌های داخل دامنه جایگزین می‌شوند؛ درس‌های سایر رشته‌ها دست‌نخورده می‌ماند.
    stmt = select(TermCourse.course_id).where(TermCourse.project_id == project_id)
    if allowed is not None:
        stmt = stmt.where(TermCourse.course_id.in_(allowed))
    current = set((await session.execute(stmt)).scalars())
    if current - chosen:
        await session.execute(delete(TermCourse).where(
            TermCourse.project_id == project_id, TermCourse.course_id.in_(current - chosen)
        ))
    now = datetime.now(timezone.utc)
    for course_id in sorted(chosen - current):
        session.add(
            TermCourse(project_id=project_id, course_id=course_id, selected_by=user.id, updated_at=now)
        )
    await session.commit()
    return {"ok": True, "count": len(chosen)}


class OfferingKindWrite(BaseModel):
    required_room_type: str | None


@router.put("/terms/{project_id}/offerings/{course_id}/room-kind", status_code=204)
async def set_offering_kind(
    project_id: int,
    course_id: int,
    payload: OfferingKindWrite,
    user: User = Depends(require_role(*_OFFERING_ROLES)),
    session: AsyncSession = Depends(get_session),
):
    from app.services.room_kinds import require_assignable_kind

    await _term(session, project_id)
    allowed = await _scope(session, user, None)
    if allowed is not None and course_id not in allowed:
        raise HTTPException(403, "این درس در دامنهٔ دسترسی شما نیست.")
    offering = await session.get(TermCourse, (project_id, course_id))
    if offering is None:
        raise HTTPException(404, "درس برای این ترم انتخاب نشده است.")
    if payload.required_room_type is not None:
        await require_assignable_kind(session, payload.required_room_type, previous=offering.required_room_type)
    offering.required_room_type = payload.required_room_type
    offering.updated_at = datetime.now(timezone.utc)
    await session.commit()


# ── برنامهٔ هفتگی (فقط‌خواندنی، نقش‌محور) ─────────────────────────────────────


@router.get("/terms/{project_id}/schedule")
async def term_schedule(
    project_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """آخرین برنامهٔ تکمیل‌شدهٔ ترم؛ مدیر سامانه/آموزش همه را می‌بینند، مدیر گروه و
    کارشناس فقط دروس رشته‌های خود، و استاد فقط کلاس‌های خودش را."""
    from app.services.report import build_report

    await _term(session, project_id)
    run = (
        await session.execute(
            select(SolverRun)
            .where(SolverRun.project_id == project_id, SolverRun.status == "completed")
            .order_by(SolverRun.id.desc())
            .limit(1)
        )
    ).scalars().first()
    if run is None:
        return {"run_id": None, "schedule": []}
    schedule = (await build_report(session, run.run_id))["schedule"]

    if user.role in (Role.SCHEDULER, Role.EDUCATION_ADMIN):
        pass
    elif user.role in DEPT_ROLES:
        courses = await scoped_course_ids(session, user) or set()
        schedule = [item for item in schedule if item["course_id"] in courses]
    else:
        mine = set()
        if user.teacher_id is not None:
            mine = set(
                (
                    await session.execute(
                        select(Section.id).where(
                            Section.project_id == project_id, Section.teacher_id == user.teacher_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        schedule = [item for item in schedule if item["section_id"] in mine]
    return {"run_id": run.run_id, "schedule": schedule}


# ── اساتیدی که کاربر می‌تواند برنامهٔ حضورشان را ویرایش کند ────────────────────


@router.get("/manageable-teachers")
async def manageable_teachers(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
):
    from app.models import TeacherCourse

    teachers = list(
        (await session.execute(select(Teacher).where(Teacher.is_active.is_(True)).order_by(Teacher.last_name)))
        .scalars()
        .all()
    )
    if user.role in (Role.SCHEDULER, Role.EDUCATION_ADMIN):
        allowed = teachers
    elif user.role in DEPT_ROLES:
        courses = await scoped_course_ids(session, user) or set()
        departments = set(
            (await session.execute(select(Course.department).where(Course.id.in_(courses or {0}))))
            .scalars()
            .all()
        )
        linked = set(
            (
                await session.execute(
                    select(TeacherCourse.teacher_id).where(TeacherCourse.course_id.in_(courses or {0}))
                )
            )
            .scalars()
            .all()
        )
        allowed = [
            t
            for t in teachers
            if not t.department or t.department in departments or t.id in linked or t.id == user.teacher_id
        ]
    else:
        allowed = [t for t in teachers if t.id == user.teacher_id]
    if user.teacher_id is not None and all(t.id != user.teacher_id for t in allowed):
        own = await session.get(Teacher, user.teacher_id)
        if own is not None:
            allowed.append(own)
    return [
        {"id": t.id, "name": t.name, "department": t.department, "is_self": t.id == user.teacher_id}
        for t in allowed
    ]
