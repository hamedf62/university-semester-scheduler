"""تخصیص حریصانهٔ استاد به بخش‌های بدون استاد (کمکی، نه بخشی از حل)."""

from collections import defaultdict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Section, Teacher, TeacherAvailability, TeacherCourse


async def assign_teachers(session: AsyncSession, project_id: int) -> int:
    sections = (
        (
            await session.execute(
                select(Section).where(
                    Section.project_id == project_id, Section.teacher_id.is_(None)
                )
            )
        )
        .scalars()
        .all()
    )
    if not sections:
        return 0

    links = (await session.execute(select(TeacherCourse))).scalars().all()
    by_course = defaultdict(list)
    for link in links:
        by_course[link.course_id].append(link.teacher_id)

    teachers = {
        t.id: t for t in (await session.execute(select(Teacher).where(Teacher.is_active))).scalars().all()
    }
    windows = defaultdict(int)
    for row in (
        await session.execute(
            select(TeacherAvailability).where(TeacherAvailability.project_id == project_id)
        )
    ).scalars().all():
        windows[row.teacher_id] += row.end_ordinal - row.start_ordinal + 1

    load = defaultdict(int)
    for section in (
        await session.execute(select(Section).where(Section.project_id == project_id))
    ).scalars().all():
        if section.teacher_id:
            load[section.teacher_id] += 1

    assigned = 0
    for section in sorted(sections, key=lambda s: -s.population):
        candidates = [tid for tid in by_course.get(section.course_id, []) if tid in teachers]
        if not candidates:
            continue
        # کمترین بار، بیشترین پنجرهٔ دسترسی
        best = min(candidates, key=lambda tid: (load[tid], -windows[tid]))
        section.teacher_id = best
        load[best] += 1
        session.add(section)
        assigned += 1
    await session.commit()
    return assigned
