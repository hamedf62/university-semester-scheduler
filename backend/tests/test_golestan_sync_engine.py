"""همگام‌سازی گلستان: فیلدهای تکمیلی، غیرفعال‌سازی، کاتالوگ و مرز نقش‌ها.

این فایل رفتارهایی را می‌آزماید که پیش‌تر پوشش نداشتند:

* چهار ستون تکمیلی گزارش ۱۱۳۱ (مرتبه، استخدام، رایانامه، همراه) در نوشتن.
* قاعدهٔ غیرفعال‌سازیِ فقط-دریافت-کامل، همراه با محافظ پاسخ ناقص.
* برنامه‌ریز خالص کاتالوگ (دروس/کلاس‌ها) و ایدمپوتنسیِ نوشتن.
* انبار کار پس‌زمینه: شناسهٔ یکتا و سقف حافظه.
* هشدار «استاد غیرفعال» در precheck.
"""

from __future__ import annotations

from app.models import Classroom, Course, Faculty, Teacher
from app.services.golestan import (
    GolestanOffering,
    GolestanTeacher,
    SyncPlan,
    apply_plan,
    plan_sync,
)
from app.services.golestan_catalog import (
    CatalogPlan,
    PlannedCourse,
    PlannedRoom,
    apply_catalog,
    course_code,
    plan_catalog,
)
from app.services.import_offerings import places_of

ROW = GolestanOffering(
    course_group="12345",
    course_name="مبانی مدیریت",
    units_total="3",
    units_practical="1",
    capacity="40",
    enrolled="38",
    faculty_name="دانشکده علوم انسانی",
    dept_name="مدیریت",
    schedule_and_room=(
        "درس(نظری): شنبه 08:00-10:00 مکان: کلاس 203 - فنی، "
        "درس(عملی): دوشنبه 10:00-12:00 مکان: سایت شماره 2"
    ),
)


# ── فیلدهای تکمیلی استاد ────────────────────────────────────────────────────


async def test_apply_writes_the_golestan_profile_fields(session):
    rows = [
        GolestanTeacher(
            code="500001",
            first_name="حمید",
            last_name="رضایی",
            department="مدیریت",
            rank="استادیار",
            employment="هیات علمی تمام وقت",
            email="h.rezaei@sau.ac.ir",
            mobile="09120000000",
        )
    ]
    result = await apply_plan(session, plan_sync([], rows))
    assert result.created == 1

    teacher = (await session.execute(select_one(Teacher))).scalars().one()
    assert teacher.rank == "استادیار"
    assert teacher.employment == "هیات علمی تمام وقت"
    assert teacher.email == "h.rezaei@sau.ac.ir"
    assert teacher.mobile == "09120000000"


async def test_repeat_sync_is_a_no_op_for_the_new_fields(session):
    rows = [GolestanTeacher(code="500001", first_name="حمید", last_name="رضایی", rank="دانشیار")]
    await apply_plan(session, plan_sync([], rows))
    teachers = list((await session.execute(select_one(Teacher))).scalars().all())
    plan = plan_sync(teachers, rows)
    assert plan.updates == [] and plan.unchanged, "دوباره‌خواندن نباید تغییر بسازد"


async def test_manual_values_survive_an_empty_golestan_field(session):
    """گلستانِ خالی نباید دادهٔ دستی را پاک کند (مثلاً تلفن ثبت‌شده در سامانه)."""
    session.add(
        Teacher(
            first_name="حمید",
            last_name="رضایی",
            name="حمید رضایی",
            code="500001",
            mobile="09129999999",
            max_sessions_per_week=20,
            is_active=True,
        )
    )
    await session.commit()
    teachers = list((await session.execute(select_one(Teacher))).scalars().all())
    plan = plan_sync(teachers, [GolestanTeacher(code="500001", first_name="حمید", last_name="رضایی")])
    await apply_plan(session, plan, known=teachers)
    stored = (await session.execute(select_one(Teacher))).scalars().one()
    assert stored.mobile == "09129999999"


# ── غیرفعال‌سازی اساتید نیامده ───────────────────────────────────────────────


def _teacher(teacher_id: int, code: str) -> Teacher:
    return Teacher(
        id=teacher_id,
        first_name="استاد",
        last_name=code,
        name=f"استاد {code}",
        code=code,
        max_sessions_per_week=20,
        is_active=True,
    )


def test_filtered_sync_never_deactivates():
    existing = [_teacher(1, "100"), _teacher(2, "200")]
    plan = plan_sync(existing, [GolestanTeacher(code="100", first_name="استاد", last_name="100")])
    assert plan.deactivations == []


def test_full_sync_deactivates_only_the_missing():
    existing = [_teacher(1, "100"), _teacher(2, "200"), _teacher(3, "300")]
    plan = plan_sync(
        existing,
        [GolestanTeacher(code="100", first_name="استاد", last_name="100")],
        deactivate_missing=True,
        max_deactivation_ratio=0.9,
    )
    assert [teacher.code for teacher in plan.deactivations] == ["200", "300"]


def test_truncated_response_is_refused_instead_of_mass_deactivation():
    """اگر بیش از نیمی از فعال‌ها نیایند، پاسخ ناقص است و هیچ‌کس غیرفعال نمی‌شود."""
    existing = [_teacher(1, "100"), _teacher(2, "200")]
    plan = plan_sync(existing, [], deactivate_missing=True)
    assert plan.deactivations == []
    assert plan.conflicts and "ناقص" in plan.conflicts[0]


def test_rows_matched_by_name_are_not_deactivated():
    """هم‌نامی که خودکار تطبیق نمی‌شود نباید «غایب» شمرده شود."""
    existing = [
        _teacher(1, "100"),
        Teacher(
            id=2,
            first_name="استاد",
            last_name="200",
            name="استاد 200",
            code="200",
            max_sessions_per_week=20,
            is_active=True,
        ),
    ]
    rows = [
        GolestanTeacher(code="100", first_name="استاد", last_name="100"),
        GolestanTeacher(first_name="استاد", last_name="200", national_code=None),
    ]
    plan = plan_sync(existing, rows, deactivate_missing=True)
    assert [teacher.id for teacher in plan.deactivations] == []


async def test_apply_deactivates_without_deleting(session):
    session.add_all([_teacher(1, "100"), _teacher(2, "200")])
    await session.commit()
    teachers = list((await session.execute(select_one(Teacher))).scalars().all())
    rows = [GolestanTeacher(code="100", first_name="استاد", last_name="100")]
    plan = plan_sync(teachers, rows, deactivate_missing=True)
    result = await apply_plan(session, plan, known=teachers)

    assert result.deactivated == 1
    stored = (await session.execute(select_one(Teacher))).scalars().all()
    assert len(stored) == 2, "رکورد غیرفعال حذف نمی‌شود"
    inactive = next(teacher for teacher in stored if teacher.code == "200")
    assert inactive.is_active is False


def test_deactivation_plan_summary_counts_them():
    plan = SyncPlan()
    plan.deactivations = [_teacher(1, "100")]
    assert plan.summary()["deactivations"] == 1
    assert plan.has_changes


# ── کاتالوگ (گزارش ۱۲۴۸) ────────────────────────────────────────────────────


def test_places_of_splits_sessions_and_keeps_rooms():
    places = places_of(ROW.schedule_and_room)
    assert len(places) == 2
    assert "203" in places[0]
    assert "سایت" in places[1]


def test_plan_catalog_creates_courses_and_rooms_once():
    plan = plan_catalog([ROW, GolestanOffering(
        course_group="12345", course_name="مبانی مدیریت (پیشرفته)",
        units_total="3", units_practical="1", enrolled="50",
        faculty_name="دانشکده علوم انسانی", dept_name="مدیریت",
        schedule_and_room="درس(نظری): یک‌شنبه 08:00-10:00 مکان: کلاس 203 - فنی",
    )], [], [])
    # یک درس با طولانی‌ترین نام، و کلاس‌های یکتا
    assert len(plan.courses_created) == 1
    assert plan.courses_created[0].name == "مبانی مدیریت (پیشرفته)"
    codes = {room.code for room in plan.rooms_created}
    assert len(codes) == len(plan.rooms_created)
    assert plan.has_changes


def test_plan_catalog_keeps_manual_course_units_in_sync():
    existing = Course(
        code="12345", name="قدیمی", units=2, units_practical=0,
        required_room_type="normal", min_population=1, max_population=80,
        department="مدیریت",
    )
    plan = plan_catalog([ROW], [existing], [])
    assert plan.courses_created == []
    updated = plan.courses_updated[0]
    assert updated.changes["name"] == "مبانی مدیریت"
    assert updated.changes["units"] == 3
    assert updated.changes["units_practical"] == 1


def test_catalog_splits_the_section_suffix_from_the_course_code():
    """«۱۲۱۲۲۶۸_۰۱» یک درس است، نه یک درس برای هر گروه."""
    assert course_code("1212268_01") == "1212268"
    assert course_code("1212268-02") == "1212268"
    assert course_code("1212268") == "1212268"

    rows = [
        GolestanOffering(
            course_group="1212268_01", course_name="مهندسی اینترنت",
            units_total="3", units_practical="0", faculty_name="فنی و مهندسی",
            dept_name="کامپیوتر",
        ),
        GolestanOffering(
            course_group="1212268_02", course_name="مهندسی اینترنت",
            units_total="3", units_practical="0", faculty_name="فنی و مهندسی",
            dept_name="کامپیوتر",
        ),
    ]
    plan = plan_catalog(rows, [], [])
    assert [course.code for course in plan.courses_created] == ["1212268"]


def test_catalog_does_not_reassign_the_faculty_of_existing_courses():
    """دانشکدهٔ درس موجود دستی/ورودی است و با همگام‌سازی جابه‌جا نمی‌شود."""
    existing = Course(
        code="12345", name="مبانی مدیریت", units=3, units_practical=1,
        required_room_type="normal", min_population=1, max_population=80,
        department="مدیریت", faculty_id=None,
    )
    plan = plan_catalog([ROW], [existing], [])
    assert plan.courses_updated == []
    assert plan.courses_unchanged == 1


def test_plan_catalog_only_grows_room_capacity():
    room = Classroom(code="E-203", name="کلاس 203", building="", capacity=20, type="normal")
    plan = plan_catalog([ROW], [], [room])
    updated = plan.rooms_updated[0]
    assert updated.changes["capacity"] > 20
    # ظرفیت بزرگ‌تر دستی کوچک نمی‌شود.
    room.capacity = 500
    assert plan_catalog([ROW], [], [room]).rooms_updated == []


async def test_apply_catalog_is_idempotent(session):
    plan = plan_catalog([ROW], [], [])
    first = await apply_catalog(session, plan)
    assert first.courses_created == 1 and first.rooms_created >= 2

    courses = list((await session.execute(select_one(Course))).scalars().all())
    rooms = list((await session.execute(select_one(Classroom))).scalars().all())
    again = await apply_catalog(session, plan_catalog([ROW], courses, rooms))
    assert again.courses_created == 0 and again.rooms_created == 0


async def test_apply_catalog_links_the_faculty(session):
    await apply_catalog(session, CatalogPlan(
        courses_created=[PlannedCourse(
            code="999", name="درس", units=2, units_practical=0,
            department="مدیریت", faculty="دانشکده علوم انسانی",
        )],
        rooms_created=[PlannedRoom(
            code="E-900", name="کلاس 900", kind="normal", capacity=30,
            faculty="دانشکده علوم انسانی",
        )],
    ))
    faculty = (await session.execute(select_one(Faculty))).scalars().one()
    course = (await session.execute(select_one(Course))).scalars().one()
    room = (await session.execute(select_one(Classroom))).scalars().one()
    assert course.faculty_id == faculty.id == room.faculty_id


# ── انبار کار پس‌زمینه ──────────────────────────────────────────────────────


def test_job_store_gives_each_run_its_own_id_and_caps_memory():
    from app.api.teachers import SyncJobStore

    store = SyncJobStore(limit=2)
    first = store.create(mode="preview")
    second = store.create(mode="preview")
    assert first["job_id"] != second["job_id"]

    store.update(first["job_id"], status="done")
    store.update(second["job_id"], status="done")
    third = store.create(mode="apply")
    assert store.get(first["job_id"]) is None, "پیرترین کار تمام‌شده حذف می‌شود"
    assert store.get(second["job_id"]) is not None
    assert store.latest()["job_id"] == third["job_id"]


def test_job_store_never_evicts_a_running_job():
    from app.api.teachers import SyncJobStore

    store = SyncJobStore(limit=1)
    running = store.create(mode="preview")
    store.update(running["job_id"], status="running")
    store.create(mode="preview")
    assert store.get(running["job_id"]) is not None


def select_one(model):
    """`select(model)` کوچک برای خوانایی آزمون‌ها."""
    from sqlmodel import select

    return select(model)
