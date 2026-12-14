import asyncio
import secrets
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
    Classroom,
    Course,
    Project,
    ProjectTeacher,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
    Term,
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
    fetch_offerings,
    fetch_teachers,
    golestan_term_code,
    mask_proxy,
    plan_sync,
)
from app.services.golestan_catalog import apply_catalog, plan_catalog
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


def _profile_fields(payload: TeacherWrite) -> dict[str, str | None]:
    """اطلاعات تکمیلی گلستان؛ رشتهٔ خالی به None تبدیل می‌شود.

    این چهار فیلد اختیاری‌اند و فرم دستی هم می‌تواند پرش کند. گلستان هنگام
    هم‌گام‌سازی فقط مقدار غیرخالی را می‌نویسد تا دادهٔ دستی پاک نشود.
    """
    result: dict[str, str | None] = {}
    for field in ("rank", "employment", "email", "mobile"):
        value = getattr(payload, field)
        result[field] = normalise(value, digits=False) or None if value is not None else None
    return result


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
    # سقف باید از تعداد واقعی اساتید بزرگ‌تر بماند وگرنه فهرست بی‌صدا بریده
    # می‌شود (پس از همگام‌سازی گلستان ۳٬۳۵۶ استاد داریم).
    limit: int = Query(5000, ge=1, le=20000),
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
    if not teachers:
        return []

    filtered = any(v is not None for v in (q, faculty_id, active))
    teacher_ids = [t.id for t in teachers if t.id is not None]

    course_map: dict[int, list[int]] = {}
    course_stmt = select(TeacherCourse.teacher_id, TeacherCourse.course_id)
    if project_id is not None:
        course_stmt = course_stmt.where(TeacherCourse.project_id == project_id)
    if filtered:
        course_stmt = course_stmt.where(TeacherCourse.teacher_id.in_(teacher_ids))
    for teacher_id, course_id in (await session.execute(course_stmt)).all():
        course_map.setdefault(teacher_id, []).append(course_id)

    section_stmt = (
        select(Section.teacher_id, func.count())
        .where(Section.teacher_id.is_not(None))
        .group_by(Section.teacher_id)
    )
    if filtered:
        section_stmt = section_stmt.where(Section.teacher_id.in_(teacher_ids))
    section_map = dict((await session.execute(section_stmt)).all())

    term_stmt = select(ProjectTeacher.teacher_id, func.count()).group_by(
        ProjectTeacher.teacher_id
    )
    if filtered:
        term_stmt = term_stmt.where(ProjectTeacher.teacher_id.in_(teacher_ids))
    term_map = dict((await session.execute(term_stmt)).all())

    avail_project_id = project_id
    if avail_project_id is None:
        active_proj = (
            (
                await session.execute(
                    select(Project.id)
                    .where(Project.is_active.is_(True))
                    .order_by(Project.id.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )
        avail_project_id = active_proj

    avail_map: dict[int, int] = {}
    if avail_project_id is not None:
        avail_stmt = (
            select(TeacherAvailability.teacher_id, func.count())
            .where(TeacherAvailability.project_id == avail_project_id)
            .group_by(TeacherAvailability.teacher_id)
        )
        if filtered:
            avail_stmt = avail_stmt.where(TeacherAvailability.teacher_id.in_(teacher_ids))
        avail_map = dict((await session.execute(avail_stmt)).all())

    return [
        TeacherOverview(
            **TeacherRead.model_validate(teacher).model_dump(),
            course_ids=sorted(course_map.get(teacher.id, [])),
            temporary_code=is_temporary_code(teacher.code),
            sections=int(section_map.get(teacher.id, 0)),
            terms=int(term_map.get(teacher.id, 0)),
            availability_windows=int(avail_map.get(teacher.id, 0)),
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
        **_profile_fields(payload),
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
    for field, value in _profile_fields(payload).items():
        # None یعنی «دست نزن»؛ فرم‌های قدیمی این چهار فیلد را نمی‌فرستند.
        if value is not None:
            setattr(teacher, field, value)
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


async def _ensure_active_project_for_teacher(
    session: AsyncSession, user: User, project_id: int
) -> None:
    project = await session.get(Project, project_id)
    if project is not None and not project.is_active:
        raise HTTPException(
            403,
            "این پروژه آرشیو شده و غیرقابل تغییر است؛ ثبت زمان و دروس فقط برای پروژهٔ فعال مجاز است.",
        )
    if user.role is Role.TEACHER and project is None:
        raise HTTPException(403, "ثبت زمان و دروس فقط برای ترم فعال پیش‌رو مجاز است.")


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
    await _ensure_active_project_for_teacher(session, user, project_id)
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
    await _ensure_active_project_for_teacher(session, user, project_id)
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
#
# این بخش فقط برای «مدیر سامانه» است: دریافت انبوهِ اساتید/کاتالوگ، نوشتن در
# پایگاه‌داده و غیرفعال‌کردن غایبان یک عملیات تعریفِ ترم جدید است و نباید در
# اختیار نقش‌های دیگر باشد.

#: هر مسیرِ همگام‌سازی گلستان فقط با این نقش باز می‌شود.
syncer = require_role(Role.SCHEDULER)


class GolestanStatus(BaseModel):
    configured: bool
    url: str
    sec_configured: bool
    proxy: str | None = None
    teachers_in_database: int
    hint: str = ""


class GolestanSyncRequest(BaseModel):
    """اگر `apply` نباشد فقط پیش‌نمایش است و هیچ چیز نوشته نمی‌شود.

    `catalog=True` گزارش ۱۲۴۸ را هم می‌خواند و دروس/کلاس‌ها را هم‌گام می‌کند.
    """

    apply: bool = False
    catalog: bool = False
    term: str | None = None
    faculty: str | None = None
    department: str | None = None
    background: bool = False


class GolestanSyncResponse(BaseModel):
    """پاسخ یک اجرای همگام‌سازی؛ در حالت پس‌زمینه همان شکل وضعیت کار را دارد."""

    job_id: str | None = None
    status: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    stage: str = ""
    progress: float = 0.0
    requested_by: str = ""
    mode: str = "preview"
    catalog: bool = False
    fetched: int = 0
    plan: dict | None = None
    result: dict | None = None
    accounts: dict | None = None
    catalog_plan: dict | None = None
    catalog_result: dict | None = None
    conflicts: list[str] = []
    skipped: list[str] = []
    message: str = ""


class GolestanJobState(GolestanSyncResponse):
    """وضعیت کار پس‌زمینهٔ همگام‌سازی (برای نظارت در رابط کاربری)."""

    job_id: str
    status: str
    started_at: datetime


class SyncJobStore:
    """کارهای همگام‌سازی در حافظه، با شناسهٔ یکتا برای هر اجرا.

    پیش‌تر کلید، نام کاربری گلستان بود؛ دو مدیر سامانه با هم یک کلید داشتند و
    کارِ دومی کار اولی را بازنویسی می‌کرد. این‌جا هر اجرا شناسهٔ خودش را دارد و
    فقط تعداد محدودی کار (پیرترین‌ها) نگه داشته می‌شود تا حافظه رشد نکند.

    کارها درون‌فرایندی‌اند؛ استقرار فعلی یک worker دارد. اگر روزی چند worker
    شد، این کلاس باید به جدول/Redis منتقل شود.
    """

    def __init__(self, limit: int = 20):
        self._jobs: dict[str, dict] = {}
        self._limit = limit

    def create(self, **fields) -> dict:
        job_id = secrets.token_hex(8)
        state = {
            "job_id": job_id,
            "status": "queued",
            "started_at": datetime.now(UTC),
            "finished_at": None,
            "message": "",
            "stage": "",
            "progress": 0.0,
            "fetched": 0,
            "plan": None,
            "result": None,
            "accounts": None,
            "catalog_plan": None,
            "catalog_result": None,
            "conflicts": [],
            "skipped": [],
            **fields,
        }
        self._jobs[job_id] = state
        # فقط کارهای پایان‌یافتهٔ قدیمی حذف می‌شوند؛ کار در حال اجرا هرگز.
        while len(self._jobs) > self._limit:
            oldest_id = next(iter(self._jobs))
            if self._jobs[oldest_id]["status"] in {"queued", "running"}:
                break
            del self._jobs[oldest_id]
        return state

    def get(self, job_id: str) -> dict | None:
        return self._jobs.get(job_id)

    def latest(self) -> dict | None:
        return next(reversed(self._jobs.values()), None) if self._jobs else None

    def update(self, job_id: str, **fields) -> None:
        state = self._jobs.get(job_id)
        if state is not None:
            state.update(fields)


GOLESTAN_JOBS = SyncJobStore()


@router.get("/golestan/status", response_model=GolestanStatus)
async def golestan_status(
    _: User = Depends(syncer),
    session: AsyncSession = Depends(get_session),
):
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


def _require_configured() -> GolestanSettings:
    settings = GolestanSettings.from_env()
    if not settings.configured:
        raise HTTPException(
            503,
            "نام کاربری/رمز وب‌سرویس گلستان تنظیم نشده است؛ GOLESTAN_LOGIN و "
            "GOLESTAN_PASS را در فایل محیط سرویس (runtime.env) بگذارید و سرویس را "
            "دوباره اجرا کنید.",
        )
    return settings


@router.post(
    "/golestan/sync",
    response_model=GolestanSyncResponse,
    responses={400: {"description": "خطای گلستان"}},
)
async def golestan_sync(
    payload: GolestanSyncRequest,
    user: User = Depends(syncer),
    session: AsyncSession = Depends(get_session),
):
    """فهرست اساتید (و در صورت درخواست، کاتالوگ) را از گلستان می‌خواند.

    بدون `apply` فقط تفاوت‌ها گزارش می‌شوند؛ هیچ رکوردی حذف نمی‌شود.
    با `apply`، اساتیدِ غایب از دریافتِ کامل غیرفعال (نه حذف) می‌شوند.
    `max_sessions_per_week` هرگز از گلستان بازنویسی نمی‌شود.

    `background=True` برای گزارش ۱۱۳۱ کامل است: تولید پاسخ چند دقیقه طول
    می‌کشد و پروکسی/مرورگر پیش از آن قطع می‌شود. در این حالت کار در پس‌زمینه
    اجرا و پیشرفتش از `GET /golestan/sync/{job_id}` خوانده می‌شود.
    """
    settings = _require_configured()

    if not payload.background:
        return await _sync_now(settings, payload, session=session)

    state = GOLESTAN_JOBS.create(
        mode="apply" if payload.apply else "preview",
        catalog=payload.catalog,
        requested_by=user.username,
    )
    asyncio.create_task(_run_sync_job(state["job_id"], settings, payload))
    return state


@router.get("/golestan/sync", response_model=GolestanJobState | None)
async def golestan_sync_latest(_: User = Depends(syncer)):
    """آخرین کار همگام‌سازی (برای بازیابی صفحه پس از بارگذاری دوباره)."""
    return GOLESTAN_JOBS.latest()


@router.get("/golestan/sync/{job_id}", response_model=GolestanJobState)
async def golestan_sync_status(job_id: str, _: User = Depends(syncer)):
    """وضعیت یک کار همگام‌سازی مشخص."""
    state = GOLESTAN_JOBS.get(job_id)
    if state is None:
        raise HTTPException(404, "کار همگام‌سازی پیدا نشد یا از حافظه پاک شده است.")
    return state


async def _run_sync_job(
    job_id: str, settings: GolestanSettings, payload: GolestanSyncRequest
) -> None:
    """کار پس‌زمینه: نشست اختصاصی خودش را می‌سازد؛ نشست درخواست بسته شده است."""
    factory = async_sessionmaker(session_engine, expire_on_commit=False)
    GOLESTAN_JOBS.update(
        job_id,
        status="running",
        stage="teachers",
        message="در حال دریافت فهرست اساتید از گلستان…",
    )
    try:
        async with factory() as session:
            response = await _sync_now(
                settings,
                payload,
                session=session,
                progress=lambda **fields: GOLESTAN_JOBS.update(job_id, **fields),
            )
        GOLESTAN_JOBS.update(
            job_id,
            status="done",
            stage="done",
            progress=1.0,
            finished_at=datetime.now(UTC),
            message=_result_message(response),
            fetched=response.fetched,
            plan=response.plan,
            result=response.result,
            accounts=response.accounts,
            catalog_plan=response.catalog_plan,
            catalog_result=response.catalog_result,
            conflicts=response.conflicts,
            skipped=response.skipped,
        )
    except GolestanError as exc:
        GOLESTAN_JOBS.update(
            job_id, status="failed", finished_at=datetime.now(UTC), message=str(exc)
        )
    except HTTPException as exc:
        # `_sync_now` خطای گلستان را برای درخواست عادی به 502 تبدیل می‌کند؛
        # در پس‌زمینه همان پیام فارسی باید در وضعیت کار دیده شود.
        GOLESTAN_JOBS.update(
            job_id,
            status="failed",
            finished_at=datetime.now(UTC),
            message=str(exc.detail),
        )
    except Exception as exc:  # noqa: BLE001 - وضعیت باید همیشه بسته شود
        GOLESTAN_JOBS.update(
            job_id,
            status="failed",
            finished_at=datetime.now(UTC),
            message=f"خطای غیرمنتظره: {type(exc).__name__}: {exc}",
        )


def _result_message(response: GolestanSyncResponse) -> str:
    parts = [f"{response.fetched} استاد دریافت شد."]
    if response.result:
        parts.append(
            f"{response.result.get('created', 0)} ثبت، "
            f"{response.result.get('updated', 0)} به‌روزرسانی، "
            f"{response.result.get('deactivated', 0)} غیرفعال."
        )
    if response.catalog_result:
        parts.append(
            f"کاتالوگ: {response.catalog_result.get('courses_created', 0)} درس جدید، "
            f"{response.catalog_result.get('rooms_created', 0)} کلاس جدید."
        )
    return " ".join(parts)


async def _sync_now(
    settings: GolestanSettings,
    payload: GolestanSyncRequest,
    *,
    session: AsyncSession,
    progress=None,
) -> GolestanSyncResponse:
    def report(**fields) -> None:
        if progress is not None:
            progress(**fields)

    filters: dict[int, tuple[str, str]] = {}
    if payload.faculty:
        filters[4] = (payload.faculty, payload.faculty)
    if payload.department:
        filters[6] = (payload.department, payload.department)

    report(stage="teachers", progress=0.05, message="در حال دریافت گزارش ۱۱۳۱ (اساتید)…")
    try:
        rows = await fetch_teachers(settings, filters=filters or None)
    except GolestanError as exc:
        raise HTTPException(502, str(exc)) from exc

    report(stage="planning", progress=0.4, message="در حال مقایسه با فهرست فعلی…")
    teachers = list((await session.execute(select(Teacher))).scalars().all())
    # غیرفعال‌سازی فقط برای دریافت کامل و بدون فیلتر امن است؛ پاسخ فیلترشده
    # فقط بخشی از اساتید را دارد و غیرفعال‌کردن بقیه فاجعه است.
    unfiltered = not payload.faculty and not payload.department
    plan = plan_sync(teachers, rows, deactivate_missing=unfiltered)
    conflicts: list[str] = []

    catalog_plan = None
    if payload.catalog:
        report(stage="catalog", progress=0.5, message="در حال دریافت گزارش ۱۲۴۸ (دروس)…")
        # کد ترم سامانه (۱۴۰۵-۱) در گزارش ۱۲۴۸ معنا ندارد؛ گِلستان آن را
        # `4051` می‌خواهد و برای هر مقدار دیگر بی‌صدا پاسخ خالی می‌دهد.
        term = golestan_term_code(
            (payload.term or "").strip() or await _latest_term_code(session)
        )
        if not term:
            conflicts.append(
                "همگام‌سازی دروس انجام نشد: کد ترم گلستان معلوم نیست. یک نیمسال تعریف "
                "کنید یا کد ترم (term) را بفرستید."
            )
        else:
            try:
                offers = await fetch_offerings(
                    settings,
                    term=term,
                    faculty=payload.faculty or "",
                    department=payload.department or "",
                )
                if offers:
                    courses = list((await session.execute(select(Course))).scalars().all())
                    rooms = list((await session.execute(select(Classroom))).scalars().all())
                    catalog_plan = plan_catalog(offers, courses, rooms)
                else:
                    # گزارش برای کد ترم ناشناخته یا ترمِ بدون ارائه، پاسخ خالی
                    # می‌دهد: این «همگام» نیست، «هیچ‌چیز پیدا نشد» است.
                    conflicts.append(
                        f"گزارش ۱۲۴۸ برای ترم {term} هیچ گروه درسی‌ای برنگرداند؛ "
                        "کد ترم را بررسی کنید."
                    )
            except GolestanError as exc:
                # شکست گزارش ۱۲۴۸ نباید همگام‌سازی اساتید را از بین ببرد.
                conflicts.append(f"دریافت کاتالوگ (گزارش ۱۲۴۸) ناموفق بود: {exc}")

    report(stage="apply", progress=0.7, message="در حال نوشتن تغییرات…")
    result = await apply_plan(session, plan, known=teachers) if payload.apply else None
    accounts = await provision_teacher_accounts(session) if payload.apply else None
    catalog_result = (
        await apply_catalog(session, catalog_plan)
        if payload.apply and catalog_plan is not None
        else None
    )
    report(stage="done", progress=1.0, message="پایان.")

    return GolestanSyncResponse(
        accounts=accounts.summary() if accounts else None,
        mode="apply" if payload.apply else "preview",
        fetched=len(rows),
        plan=plan.summary(),
        result=result.summary() if result else None,
        catalog_plan=catalog_plan.summary() if catalog_plan else None,
        catalog_result=catalog_result.summary() if catalog_result else None,
        conflicts=(result.conflicts if result else plan.conflicts) + conflicts,
        skipped=result.skipped if result else [],
    )


async def _latest_term_code(session: AsyncSession) -> str:
    term = (
        await session.execute(
            select(Term).order_by(Term.year.desc(), Term.semester.desc())
        )
    ).scalars().first()
    return term.code if term is not None else ""
