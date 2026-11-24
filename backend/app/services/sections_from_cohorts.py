"""تبدیل (گروه ورودی → درس) به بخش‌های درسی قابل برنامه‌ریزی.

دو گروه که یک درس مشترک می‌گیرند فقط وقتی در یک بخش ادغام می‌شوند که
جمعیتشان در بزرگ‌ترین کلاس مناسب جا شود؛ وگرنه بخش جدا لازم است، چون
برنامه‌ریزی نمی‌تواند دانشجو را در کلاسی کوچک‌تر بنشاند.
"""

from collections import defaultdict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.models import Classroom, Course, Section, SectionGroup, StudentGroup
from app.models.auth import CohortCourse
from app.models.enums import RoomType


async def generate_sections(
    session: AsyncSession, project_id: int, program_id: int | None = None, replace: bool = False
) -> int:
    """بخش‌ها را از پیوندهای گروه-درس می‌سازد و تعداد بخش‌های ساخته‌شده را برمی‌گرداند."""
    links = (
        await session.execute(
            select(CohortCourse).where(CohortCourse.project_id == project_id)
        )
    ).scalars().all()
    if program_id is not None:
        allowed = set(
            (
                await session.execute(
                    select(StudentGroup.id).where(StudentGroup.program_id == program_id)
                )
            )
            .scalars()
            .all()
        )
        links = [link for link in links if link.group_id in allowed]
    if not links:
        return 0

    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    groups = {g.id: g for g in (await session.execute(select(StudentGroup))).scalars().all()}
    rooms = list(
        (await session.execute(select(Classroom).where(Classroom.is_active))).scalars().all()
    )
    sizes: dict[str, int] = {}
    for room in rooms:
        kind = _kind(room)
        sizes[kind] = max(sizes.get(kind, 0), room.capacity)

    by_course: dict[int, list] = defaultdict(list)
    for link in links:
        by_course[link.course_id].append(link)
    course_ids = list(by_course.keys())

    if replace:
        existing = (
            (
                await session.execute(
                    select(Section).where(
                        Section.project_id == project_id, Section.course_id.in_(course_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        for section in existing:
            await session.execute(
                delete(SectionGroup).where(SectionGroup.section_id == section.id)
            )
            await session.delete(section)
        await session.commit()

    # بخش‌هایی که از قبل برای این درس‌ها وجود دارند دست‌نخورده می‌مانند
    already = set(
        (
            await session.execute(
                select(Section.course_id).where(
                    Section.project_id == project_id, Section.course_id.in_(course_ids)
                )
            )
        )
        .scalars()
        .all()
    )

    created = 0
    for course_id, rows in by_course.items():
        course = courses.get(course_id)
        if course is None or course_id in already:
            continue

        capacity = sizes.get(
            course.required_room_type.value
            if isinstance(course.required_room_type, RoomType)
            else str(course.required_room_type or RoomType.NORMAL.value),
            0,
        )

        # بزرگ‌ترین گروه‌ها اول تا بسته‌بندی ظرفیت بهینه شود (first-fit decreasing)
        bins: list[list] = []
        for row in sorted(rows, key=lambda r: -r.population):
            for bucket in bins:
                if capacity and sum(item.population for item in bucket) + row.population <= capacity:
                    bucket.append(row)
                    break
            else:
                # بدون کلاس مناسب، یا گروهی که تنها هم جا نمی‌شود: بخش مستقل
                bins.append([row])

        for index, bucket in enumerate(bins, start=1):
            section = Section(
                project_id=project_id,
                course_id=course_id,
                code=f"{index:02d}",
                population=sum(item.population for item in bucket),
                required_room_type=course.required_room_type,
            )
            session.add(section)
            await session.flush()
            for row in bucket:
                if row.group_id in groups:
                    session.add(SectionGroup(section_id=section.id, group_id=row.group_id))
            created += 1

    await session.commit()
    return created


def _kind(room) -> str:
    return room.type.value if isinstance(room.type, RoomType) else str(room.type or "normal")