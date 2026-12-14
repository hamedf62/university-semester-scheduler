import asyncio
from datetime import UTC, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import delete, select

from app.db import engine as session_engine
from app.db import get_session
from app.models import (
    Project,
    ProjectTeacher,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
)
from app.models.auth import CohortCourse, Role, User
from app.models.teaching import Section
from app.schemas.catalog import TeacherOverview, TeacherRead, TeacherWrite
from app.services.auth import can_edit_teacher, current_user, require_role
from app.services.availability_parser import parse_availability
from app.services.golestan import (
    GolestanError,
    GolestanSettings,
    apply_plan,
    fetch_teachers,
    mask_proxy,
    plan_sync,
)
from app.services.teacher_accounts import provision_teacher_accounts
from app.services.teacher_identity import (
    is_temporary_code,
    normalise,
    split_full_name,
    validate_identity,
)

router = APIRouter(prefix="/teachers", tags=["Teachers"])

#: هر سه نقش علمی/آموزشی می‌توانند استاد وارد کنند.
_MANAGERS = (Role.SCHEDULER, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT)
manager = require_role(*_MANAGERS)
destructor = require_role(Role.SCHEDULER)
#: به‌روزرسانی فهرست اساتید از گلستان: مدیر سامانه (ارشد) و مدیر آموزش.
syncer = require_role(Role.SCHEDULER, Role.EDUCATION_ADMIN)
#: فهرست اساتید حاوی کد ملی (= رمز پیش‌فرض) است؛ نقش «استاد» نباید آن را ببیند.
viewer = require_role(*_MANAGERS, Role.EDUCATION_ADMIN)


def _payload_identity(payload: TeacherWrite) -> dict:
    first, last = payload.first_name, payload.last_name
    if (not first or not last) and payload.name:
        hint_first, hint_last = split_full_name(payload.name)
        first = first or hint_first
        last = last or hint_last
    try:
        return validate_identity(first, last, payload.code, payload.national_code)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


async def _ensure_unique(
    session: AsyncSession,
    *,
    code: str | None,
    national_code: str | None,
    exclude_id: int | None = None,
) -> None:
    if code:
        stmt = select(Teacher.id, Teacher.name).where(Teacher.code == code)
        if exclude_id:
            stmt = stmt.where(Teacher.id != exclude_id)
        row = (await session.execute(stmt)).first()
        if row:
            raise HTTPException(
                409, f"شمارهٔ استادی «{code}» قبلاً برای «{row[1]}» ثبت شده است."
            )
    if national_code:
        stmt = select(Teacher.id, Teacher.name).where(Teacher.national_code == national_code)
        if exclude_id:
            stmt = stmt.where(Teacher.id != exclude_id)
        row = (await session.execute(stmt)).first()
        if row:
            raise HTTPException(
                409, f"کد ملی «{national_code}» قبلاً برای «{row[1]}» ثبت شده است."
            )


def _scope_payload(user: User, identity: dict, faculty_id: int | None) -> int | None:
    """کارشناسِ یک دانشکده فقط استاد دانشکدهٔ خودش را ثبت می‌کند."""
    if user.role is Role.DEPARTMENT_EXPERT and user.faculty_id:
        if faculty_id is not None and faculty_id != user.faculty_id:
            raise HTTPException(403, "ثبت استاد برای دانشکدهٔ دیگر مجاز نیست.")
        return user.faculty_id
    return faculty_id


@router.get("/overview", response_model=list[TeacherOverview])
async def teacher_overview(
    q: Optional[str] = None,
    faculty_id: Optional[int] = None,
    active: Optional[bool] = None,
    project_id: Optional[int] = None,
    limit: int = Query(1000, ge=1, le=2000),
    _: User = Depends(viewer),
    session: AsyncSession = Depends(get_session),
):
    """فهرست مدیریت اساتید به‌همراه دروس قابل تدریس و بار آموزشی.

    سه پرس‌وجوی تجمیعی دارد (نه N+1) تا فهرست چند‌صد نفره سریع بماند.
    """
    stmt = select(Teacher)
    if q:
        needle = normalise(q)  # ارقام فارسی و «ي/ك» عربی هم پیدا شوند
        stmt = stmt.where(
            or_(
                Teacher.name.contains(needle),
                Teacher.code.contains(needle),
                Teacher.national_code.contains(needle),
            )
        )
    if faculty_id is not None:
        stmt = stmt.where(Teacher.faculty_id == faculty_id)
    if active is not None:
        stmt = stmt.where(Teacher.is_active == active)
    stmt = stmt.order_by(Teacher.last_name, Teacher.first_name).limit(limit)
    teachers = (await session.execute(stmt)).scalars().all()

    course_map: dict[int, list[int]] = {}
    course_stmt = select(TeacherCourse.teacher_id, TeacherCourse.course_id)
    if project_id is not None:
        course_stmt = course_stmt.where(TeacherCourse.project_id == project_id)
    for teacher_id, course_id in (await session.execute(course_stmt)).all():
        course_map.setdefault(teacher_id, []).append(course_id)

    section_map = dict(
        (
            await session.execute(
                select(Section.teacher_id, func.count())
                .where(Section.teacher_id.is_not(None))
                .group_by(Section.teacher_id)
            )
        ).all()
    )
    term_map = dict(
        (
            await session.execute(
                select(ProjectTeacher.teacher_id, func.count()).group_by(
                    ProjectTeacher.teacher_id
                )
            )
        ).all()
    )

    return [
        TeacherOverview(
            **TeacherRead.model_validate(teacher).model_dump(),
            course_ids=sorted(course_map.get(teacher.id, [])),
            temporary_code=is_temporary_code(teacher.code),
            sections=int(section_map.get(teacher.id, 0)),
            terms=int(term_map.get(teacher.id, 0)),
        )
        for teacher in teachers
    ]


@router.get("")
async def list_teachers(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=1000),
    q: Optional[str] = None,
    _: User = Depends(viewer),
    session: AsyncSession = Depends(get_session),
):
    return await _page(session, page, size, q)


async def _page(session: AsyncSession, page: int, size: int, q: str | None):
    stmt = select(Teacher)
    if q:
        needle = normalise(q)
        stmt = stmt.where(
            or_(
                Teacher.name.contains(needle),
                Teacher.first_name.contains(needle),
                Teacher.last_name.contains(needle),
                Teacher.code.contains(needle),
                Teacher.national_code.contains(needle),
            )
        )
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        (
            await session.execute(
                stmt.order_by(Teacher.last_name)
                .offset((page - 1) * size)
                .limit(size)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [TeacherRead.model_validate(row).model_dump() for row in rows],
        "total": total,
        "page": page,
        "size": size,
    }


@router.get("/{teacher_id}", response_model=TeacherRead)
async def get_teacher(
    teacher_id: int, _: User = Depends(viewer), session: AsyncSession = Depends(get_session)
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "استاد پیدا نشد.")
    return TeacherRead.model_validate(teacher)


@router.post("", response_model=TeacherRead, status_code=201)
async def create_teacher(
    payload: TeacherWrite,
    user: User = Depends(manager),
    session: AsyncSession = Depends(get_session),
):
    identity = _payload_identity(payload)
    await _ensure_unique(
        session, code=identity["code"], national_code=identity["national_code"]
    )
    teacher = Teacher(
        **identity,
        faculty_id=_scope_payload(user, identity, payload.faculty_id),
        department=normalise(payload.department or "", digits=False),
        max_sessions_per_week=payload.max_sessions_per_week,
        is_active=payload.is_active,
    )
    session.add(teacher)
    await session.commit()
    await session.refresh(teacher)
    return TeacherRead.model_validate(teacher)


@router.put("/{teacher_id}", response_model=TeacherRead)
async def update_teacher(
    teacher_id: int,
    payload: TeacherWrite,
    user: User = Depends(manager),
    session: AsyncSession = Depends(get_session),
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "استاد پیدا نشد.")
    identity = _payload_identity(payload)
    await _ensure_unique(
        session,
        code=identity["code"],
        national_code=identity["national_code"],
        exclude_id=teacher_id,
    )
    for field, value in identity.items():
        setattr(teacher, field, value)
    teacher.faculty_id = _scope_payload(user, identity, payload.faculty_id)
    # None یعنی «دست نزن»؛ فرم‌های قدیمی که این فیلد را نمی‌فرستند داده را پاک نکنند.
    if payload.department is not None:
        teacher.department = normalise(payload.department, digits=False)
    teacher.max_sessions_per_week = payload.max_sessions_per_week
    teacher.is_active = payload.is_active
    session.add(teacher)
    await session.commit()
    await session.refresh(teacher)
    return TeacherRead.model_validate(teacher)


@router.delete("/{teacher_id}", status_code=204)
async def delete_teacher(
    teacher_id: int,
    user: User = Depends(destructor),
    session: AsyncSession = Depends(get_session),
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "استاد پیدا نشد.")
    used = (
        await session.execute(
            select(func.count()).select_from(Section).where(Section.teacher_id == teacher_id)
        )
    ).scalar_one()
    cohorts = (
        await session.execute(
            select(func.count()).select_from(CohortCourse).where(CohortCourse.teacher_id == teacher_id)
        )
    ).scalar_one()
    if used or cohorts:
        raise HTTPException(
            409,
            f"«{teacher.name}» در {used} گروه درس برنامه‌ریزی‌شده استفاده شده است؛ "
            "برای حذف، ابتدا استادِ آن گروه‌ها را تغییر دهید یا استاد را غیرفعال کنید.",
        )
    for model in (TeacherCourse, TeacherAvailability, ProjectTeacher):
        await session.execute(delete(model).where(model.teacher_id == teacher_id))
    await session.delete(teacher)
    await session.commit()


class AvailabilityWindow(BaseModel):
    day_of_week: int
    start_ordinal: int
    end_ordinal: int


async def ensure_project_teacher(session: AsyncSession, project_id: int, teacher_id: int) -> None:
    """ثبت ساعت حضور، استاد را به‌طور خودکار عضو اساتید آن ترم می‌کند."""
    existing = await session.get(ProjectTeacher, (project_id, teacher_id))
    if existing is None:
        session.add(ProjectTeacher(project_id=project_id, teacher_id=teacher_id))


@router.get("/{teacher_id}/availability", response_model=list[AvailabilityWindow])
async def get_availability(
    teacher_id: int, project_id: int, session: AsyncSession = Depends(get_session)
):
    stmt = select(TeacherAvailability).where(
        TeacherAvailability.teacher_id == teacher_id,
        TeacherAvailability.project_id == project_id,
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        AvailabilityWindow(
            day_of_week=row.day_of_week,
            start_ordinal=row.start_ordinal,
            end_ordinal=row.end_ordinal,
        )
        for row in rows
    ]


async def _require_availability_access(session, user: User, teacher_id: int) -> None:
    """مدیر سامانه، خودِ استاد، و مدیر گروه/کارشناسِ رشتهٔ او حضور را ویرایش می‌کنند."""
    if not await can_edit_teacher(session, user, teacher_id):
        raise HTTPException(403, "اجازهٔ ویرایش برنامهٔ حضور این استاد را ندارید.")


@router.put("/{teacher_id}/availability", status_code=204)
async def replace_availability(
    teacher_id: int,
    project_id: int,
    windows: list[AvailabilityWindow],
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "استاد پیدا نشد.")
    await _require_availability_access(session, user, teacher_id)
    await set_windows(session, teacher_id, project_id, windows)
    await ensure_project_teacher(session, project_id, teacher_id)
    await session.commit()


async def set_windows(session, teacher_id: int, project_id: int, windows) -> None:
    await session.execute(
        delete(TeacherAvailability).where(
            TeacherAvailability.teacher_id == teacher_id,
            TeacherAvailability.project_id == project_id,
        )
    )
    for window in windows:
        start = window.start_ordinal if hasattr(window, "start_ordinal") else window["start_ordinal"]
        end = window.end_ordinal if hasattr(window, "end_ordinal") else window["end_ordinal"]
        day = window.day_of_week if hasattr(window, "day_of_week") else window["day_of_week"]
        if end < start:
            raise HTTPException(422, "پایان پنجره نباید پیش از شروع آن باشد.")
        session.add(
            TeacherAvailability(
                teacher_id=teacher_id,
                project_id=project_id,
                day_of_week=day,
                start_ordinal=start,
                end_ordinal=end,
            )
        )


@router.get("/{teacher_id}/courses", response_model=list[int])
async def get_teacher_courses(
    teacher_id: int,
    project_id: int,
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(TeacherCourse.course_id)
        .where(TeacherCourse.project_id == project_id)
        .where(TeacherCourse.teacher_id == teacher_id)
    )
    return list((await session.execute(stmt)).scalars().all())


@router.put("/{teacher_id}/courses", status_code=204)
async def replace_teacher_courses(
    teacher_id: int,
    project_id: int,
    course_ids: list[int],
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """دروس قابل تدریس استاد را برای همان ترم جایگزین می‌کند."""
    await _require_availability_access(session, user, teacher_id)
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "استاد پیدا نشد.")
    if await session.get(Project, project_id) is None:
        raise HTTPException(404, "ترم انتخاب‌شده پیدا نشد.")
    await session.execute(
        delete(TeacherCourse)
        .where(TeacherCourse.project_id == project_id)
        .where(TeacherCourse.teacher_id == teacher_id)
    )
    for course_id in set(course_ids):
        session.add(
            TeacherCourse(project_id=project_id, teacher_id=teacher_id, course_id=course_id)
        )
    await session.commit()


class AvailabilityParseRequest(BaseModel):
    text: str


@router.post("/{teacher_id}/availability:parse")
async def parse_and_store_availability(
    teacher_id: int,
    project_id: int,
    payload: AvailabilityParseRequest,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    await _require_availability_access(session, user, teacher_id)
    windows = parse_availability(payload.text)
    if not windows:
        raise HTTPException(422, "هیچ پنجرهٔ معتبری پیدا نشد. مثال: یکشنبه‌ها ۱۲ تا ۲۰")
    await set_windows(session, teacher_id, project_id, windows)
    await ensure_project_teacher(session, project_id, teacher_id)
    await session.commit()
    return windows


# ── همگام‌سازی فهرست اساتید با وب‌سرویس گلستان (گزارش ۱۱۳۱) ──────────────────


class GolestanStatus(BaseModel):
    configured: bool
    url: str
    sec_configured: bool
    proxy: str | None = None
    teachers_in_database: int
    hint: str = ""


class GolestanSyncRequest(BaseModel):
    """اگر `apply` نباشد فقط پیش‌نمایش است و هیچ چیز نوشته نمی‌شود."""

    apply: bool = False
    faculty: str | None = None
    department: str | None = None
    background: bool = False


#: وضعیت کار پس‌زمینهٔ همگام‌سازی، به ازای هر کاربر وب‌سرویس. فرایند تک‌کاره
#: است، پس یک نگاشت ساده برای تکرارِ هم‌زمان و نظارت کافی است.
GOLESTAN_JOBS: dict[str, dict] = {}


class GolestanSyncResponse(BaseModel):
    mode: str
    fetched: int = 0
    plan: dict | None = None
    result: dict | None = None
    accounts: dict | None = None
    conflicts: list[str] = []
    skipped: list[str] = []


class GolestanJobState(BaseModel):
    """وضعیت کار پس‌زمینهٔ همگام‌سازی (برای نظارت در رابط کاربری)."""

    status: str
    started_at: datetime
    finished_at: datetime | None = None
    message: str = ""
    mode: str = "preview"
    fetched: int = 0
    plan: dict | None = None
    result: dict | None = None
    accounts: dict | None = None
    conflicts: list[str] = []
    skipped: list[str] = []


@router.get("/golestan/status", response_model=GolestanStatus)
async def golestan_status(session: AsyncSession = Depends(get_session)):
    """آیا اتصال گلستان تنظیم شده است؟ (پیش‌نیاز دکمهٔ دریافت اساتید)"""
    settings = GolestanSettings.from_env()
    total = (await session.execute(select(func.count()).select_from(Teacher))).scalar_one()
    hint = ""
    if not settings.configured:
        hint = (
            "GOLESTAN_LOGIN و GOLESTAN_PASS را در /etc/university-scheduler.env (برای سرویس) "
            "یا backend/.env (برای خط فرمان) بگذارید و سرویس را دوباره اجرا کنید."
        )
    return GolestanStatus(
        configured=settings.configured,
        url=settings.url,
        sec_configured=bool(settings.sec),
        proxy=mask_proxy(settings.proxy),
        teachers_in_database=total,
        hint=hint,
    )


@router.post(
    "/golestan/sync",
    response_model=GolestanSyncResponse | GolestanJobState,
    responses={400: {"description": "خطای گلستان"}},
)
async def golestan_sync(
    payload: GolestanSyncRequest,
    user: User = Depends(syncer),
    session: AsyncSession = Depends(get_session),
):
    """فهرست کامل اساتید را از گلستان می‌خواند و (با apply) در پایگاه‌داده می‌نویسد.

    بدون `apply` فقط تفاوت‌ها گزارش می‌شوند؛ رکوردی حذف نمی‌شود و
    `max_sessions_per_week`/`is_active` هم تغییر نمی‌کنند.

    `background=True` برای گزارش ۱۱۳۱ کامل است: تولید پاسخ چند دقیقه طول
    می‌کشد و پروکسی/مرورگر پیش از آن قطع می‌شود. در این حالت کار در پس‌زمینه
    اجرا و پیشرفتش از `GET /golestan/sync` خوانده می‌شود.
    """
    settings = GolestanSettings.from_env()
    if not settings.configured:
        raise HTTPException(
            503,
            "نام کاربری/رمز وب‌سرویس گلستان تنظیم نشده است؛ GOLESTAN_LOGIN و "
            "GOLESTAN_PASS را در فایل محیط سرویس (runtime.env) بگذارید و سرویس را "
            "دوباره اجرا کنید.",
        )

    if payload.background:
        state = GOLESTAN_JOBS.get(settings.login or "-")
        if state and state["status"] == "running":
            return _job_response(state)
        state = {
            "status": "queued",
            "started_at": datetime.now(UTC),
            "finished_at": None,
            "message": "",
            "mode": "apply" if payload.apply else "preview",
            "fetched": 0,
            "plan": None,
            "result": None,
            "accounts": None,
            "conflicts": [],
            "skipped": [],
        }
        GOLESTAN_JOBS[settings.login or "-"] = state
        asyncio.create_task(_run_sync_job(settings, payload))
        return _job_response(state)

    return await _sync_now(settings, payload, session)


def _job_response(state: dict) -> dict:
    return dict(state)


async def _run_sync_job(settings: GolestanSettings, payload: GolestanSyncRequest) -> None:
    """کار پس‌زمینه: نشست اختصاصی خودش را می‌سازد؛ نشست درخواست بسته شده است."""
    state = GOLESTAN_JOBS[settings.login or "-"]
    factory = async_sessionmaker(session_engine, expire_on_commit=False)
    try:
        state["status"] = "running"
        state["message"] = "در حال دریافت فهرست اساتید از گلستان…"
        async with factory() as session:
            response = await _sync_now(settings, payload, session)
        state.update(
            status="done",
            finished_at=datetime.now(UTC),
            message=f"{response.fetched} استاد دریافت شد.",
            fetched=response.fetched,
            plan=response.plan,
            result=response.result,
            accounts=response.accounts,
            conflicts=response.conflicts,
            skipped=response.skipped,
        )
    except GolestanError as exc:
        state.update(status="failed", finished_at=datetime.now(UTC), message=str(exc))
    except Exception as exc:  # noqa: BLE001 - وضعیت باید همیشه بسته شود
        state.update(
            status="failed",
            finished_at=datetime.now(UTC),
            message=f"خطای غیرمنتظره: {type(exc).__name__}: {exc}",
        )


@router.get("/golestan/sync", response_model=GolestanJobState)
async def golestan_sync_status(
    user: User = Depends(syncer),
):
    """آخرین وضعیت کار همگام‌سازی اساتید."""
    settings = GolestanSettings.from_env()
    state = GOLESTAN_JOBS.get(settings.login or "-")
    if state is None:
        raise HTTPException(404, "هنوز همگام‌سازی‌ای اجرا نشده است.")
    return state


async def _sync_now(
    settings: GolestanSettings,
    payload: GolestanSyncRequest,
    session: AsyncSession,
) -> GolestanSyncResponse:
    filters: dict[int, tuple[str, str]] = {}
    if payload.faculty:
        filters[4] = (payload.faculty, payload.faculty)
    if payload.department:
        filters[6] = (payload.department, payload.department)

    try:
        rows = await fetch_teachers(settings, filters=filters or None)
    except GolestanError as exc:
        raise HTTPException(502, str(exc)) from exc

    teachers = list((await session.execute(select(Teacher))).scalars().all())
    plan = plan_sync(teachers, rows)
    result = await apply_plan(session, plan) if payload.apply else None
    accounts = await provision_teacher_accounts(session) if payload.apply else None

    return GolestanSyncResponse(
        accounts=accounts.summary() if accounts else None,
        mode="apply" if payload.apply else "preview",
        fetched=len(rows),
        plan=plan.summary(),
        result=result.summary() if result else None,
        conflicts=(result.conflicts if result else plan.conflicts),
        skipped=result.skipped if result else [],
    )