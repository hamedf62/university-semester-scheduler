"""فهرست جامع برنامه‌ها: سراسری، استاد، گروه، کلاس."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import (
    Assignment,
    Classroom,
    Course,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TimeSlot,
    UnassignedSession,
)
from app.services.patterns import meeting_weeks, week_label

DAY_NAMES = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


async def build_report(session: AsyncSession, run_id: str) -> dict:
    slots = {s.id: s for s in (await session.execute(select(TimeSlot))).scalars().all()}
    rows = (
        (await session.execute(select(Assignment).where(Assignment.run_id == run_id)))
        .scalars()
        .all()
    )
    section_ids = {row.section_id for row in rows}
    sections = (
        {
            s.id: s
            for s in (
                await session.execute(select(Section).where(Section.id.in_(section_ids)))
            ).scalars().all()
        }
        if section_ids
        else {}
    )
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teachers = {t.id: t for t in (await session.execute(select(Teacher))).scalars().all()}
    rooms = {r.id: r for r in (await session.execute(select(Classroom))).scalars().all()}
    links = (
        (
            await session.execute(
                select(SectionGroup).where(SectionGroup.section_id.in_(section_ids))
            )
        )
        .scalars()
        .all()
        if section_ids
        else []
    )
    group_ids = {link.group_id for link in links}
    groups = (
        {
            g.id: g
            for g in (
                await session.execute(
                    select(StudentGroup).where(StudentGroup.id.in_(group_ids))
                )
            ).scalars().all()
        }
        if group_ids
        else {}
    )

    groups_by_section = {}
    for link in links:
        groups_by_section.setdefault(link.section_id, []).append(link.group_id)

    schedule = []
    for row in rows:
        section = sections.get(row.section_id)
        slot = slots.get(row.timeslot_id)
        if not section or not slot:
            continue
        course = courses.get(section.course_id)
        teacher = teachers.get(section.teacher_id) if section.teacher_id else None
        room = rooms.get(row.room_id)
        gids = groups_by_section.get(section.id, [])
        # برچسب هفته از همان الگوی حل‌کننده گرفته می‌شود، نه از کل بخش
        pattern = meeting_weeks(
            course.units if course else 1,
            section.meetings_override,
            section.week_parity,
        )
        meet_weeks = (
            pattern[row.meeting_index]
            if row.meeting_index < len(pattern)
            else pattern[0]
        )
        schedule.append(
            {
                "run_id": run_id,
                "day": slot.day_of_week,
                "day_name": DAY_NAMES[slot.day_of_week],
                "ordinal": slot.ordinal,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "course_code": course.code if course else "",
                "course_name": course.name if course else "",
                "units": course.units if course else 0,
                "section_code": section.code,
                "teacher_name": teacher.name if teacher else "",
                "group_names": "، ".join(groups[g].name for g in gids if g in groups),
                "room_name": room.name if room else "",
                "room_capacity": room.capacity if room else 0,
                "population": section.population,
                "meeting_index": row.meeting_index,
                "weeks": list(meet_weeks),
                "week_parity": week_label(meet_weeks),
            }
        )
    schedule.sort(key=lambda item: (item["day"], item["ordinal"]))

    unassigned = (
        (
            await session.execute(
                select(UnassignedSession).where(UnassignedSession.run_id == run_id)
            )
        )
        .scalars()
        .all()
    )
    unassigned_rows = [
        {
            "section_id": u.section_id,
            "meeting_index": u.meeting_index,
            "reason": u.reason,
            "course_name": courses[sections[u.section_id].course_id].name
            if u.section_id in sections and sections[u.section_id].course_id in courses
            else "",
        }
        for u in unassigned
    ]

    by_teacher = {}
    by_group = {}
    by_room = {}
    for item in schedule:
        by_teacher.setdefault(item["teacher_name"] or "—", []).append(item)
        for name in (item["group_names"] or "—").split("، "):
            by_group.setdefault(name or "—", []).append(item)
        by_room.setdefault(item["room_name"] or "—", []).append(item)

    return {
        "run_id": run_id,
        "schedule": schedule,
        "unassigned": unassigned_rows,
        "by_teacher": by_teacher,
        "by_group": by_group,
        "by_room": by_room,
    }
