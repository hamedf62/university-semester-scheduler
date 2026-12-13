"""تبدیل (گروه ورودی → درس → استاد) به بخش‌های درسی قابل برنامه‌ریزی.

هر گروه درس یک استاد دارد؛ گروه‌هایی که یک درس مشترک با «همان استاد»
می‌گیرند فقط وقتی در یک بخش ادغام می‌شوند که جمعیتشان در بزرگ‌ترین کلاس
مناسب جا شود. درس مشترک با استاد متفاوت هرگز در یک بخش ادغام نمی‌شود.
"""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.models import (
    Course,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherCourse,
)
from app.models.auth import CohortCourse
from app.models.enums import RoomType
from app.services.effective_kind import effective_room_kind, offering_kinds
from app.services.term_data import active_classrooms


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

    missing = sorted({link.course_id for link in links if link.teacher_id is None})
    if missing:
        raise HTTPException(
            422,
            "برای این درس‌ها استاد انتخاب نشده است: "
            + "، ".join(f"#{cid}" for cid in missing[:10])
            + ". در گام «دروس هر گروه» استاد هر درس را انتخاب کنید.",
        )

    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    groups = {g.id: g for g in (await session.execute(select(StudentGroup))).scalars().all()}
    teachers = {
        t.id: t for t in (await session.execute(select(Teacher).where(Teacher.is_active))).scalars().all()
    }
    capable = {
        (link.teacher_id, link.course_id)
        for link in (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == project_id)
            )
        ).scalars().all()
    }
    for link in links:
        if link.teacher_id not in teachers:
            raise HTTPException(
                422, f"استاد گروه درس #{link.course_id} حذف یا غیرفعال شده است؛ دوباره انتخاب کنید."
            )
        if (link.teacher_id, link.course_id) not in capable:
            raise HTTPException(
                422,
                f"استاد «{teachers[link.teacher_id].name}» برای درس "
                f"«{courses[link.course_id].name if link.course_id in courses else link.course_id}» "
                "تعریف نشده است.",
            )

    rooms = await active_classrooms(session, project_id)
    term_kinds = await offering_kinds(session, project_id)
    sizes: dict[str, int] = {}
    for room in rooms:
        kind = _kind(room)
        sizes[kind] = max(sizes.get(kind, 0), room.capacity)

    # کلید دوتایی (درس، استاد): یک درس می‌تواند چند استاد داشته باشد.
    by_offering: dict[tuple[int, int], list] = defaultdict(list)
    for link in links:
        by_offering[(link.course_id, link.teacher_id or 0)].append(link)
    course_ids = sorted({course_id for course_id, _ in by_offering})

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

    # بخش‌هایی که از قبل برای این (درس، استاد)ها وجود دارند دست‌نخورده می‌مانند
    already = set(
        (
            await session.execute(
                select(Section.course_id, Section.teacher_id).where(
                    Section.project_id == project_id, Section.course_id.in_(course_ids)
                )
            )
        ).all()
    )

    created = 0
    for (course_id, teacher_id), rows in by_offering.items():
        course = courses.get(course_id)
        if course is None or (course_id, teacher_id) in already:
            continue

        kind = effective_room_kind(None, term_kinds.get(course_id), course.required_room_type)
        capacity = sizes.get(kind, 0)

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
                teacher_id=teacher_id,
                code=f"{index:02d}",
                population=sum(item.population for item in bucket),
                required_room_type=None,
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