"""فهرست جامع برنامه‌ها: سراسری، استاد، گروه، کلاس."""

import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import (
    Assignment,
    Classroom,
    Course,
    Section,
    SectionGroup,
    SolverRun,
    StudentGroup,
    Teacher,
    TimeSlot,
    UnassignedSession,
)
from app.services.patterns import meeting_weeks, week_label

DAY_NAMES = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


async def build_report(session: AsyncSession, run_id: str) -> dict:
    run = (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id))).scalar_one_or_none()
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

    groups_by_section: dict[int, list] = {}
    for link in links:
        groups_by_section.setdefault(link.section_id, []).append(link)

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
        group_labels = []
        for link in gids:
            g_obj = groups.get(link.group_id)
            if not g_obj:
                continue
            if link.subgroup_index > 0 and link.subgroup_count > 1:
                group_labels.append(f"{g_obj.name} (گروه {link.subgroup_index} از {link.subgroup_count})")
            else:
                group_labels.append(g_obj.name)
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
                "course_id": course.id if course else None,
                "section_id": section.id,
                "department": course.department if course else "",
                "notes": section.notes,
                "section_code": section.code,
                "teacher_name": teacher.name if teacher else "",
                "group_names": "، ".join(group_labels),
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
    by_department = {}
    for item in schedule:
        by_teacher.setdefault(item["teacher_name"] or "بدون استاد", []).append(item)
        by_department.setdefault(item["department"] or "—", []).append(item)
        for name in (item["group_names"] or "—").split("، "):
            by_group.setdefault(name or "—", []).append(item)
        by_room.setdefault(item["room_name"] or "—", []).append(item)

    per_day = {day: 0 for day in DAY_NAMES}
    per_ordinal = {ordinal: 0 for ordinal in range(6)}
    for item in schedule:
        per_day[item["day_name"]] += 1
        per_ordinal[item["ordinal"]] = per_ordinal.get(item["ordinal"], 0) + 1

    return {
        "run_id": run_id,
        "status": run.status if run else None,
        "policy": json.loads(run.config_json).get('policy') if run else None,
        "metrics": json.loads(run.metrics_json) if run else {},
        "schedule": schedule,
        "unassigned": unassigned_rows,
        "by_teacher": by_teacher,
        "by_group": by_group,
        "by_room": by_room,
        "by_department": by_department,
        "summary": {
            "sessions": len(schedule),
            "unassigned": len(unassigned_rows),
            "teachers": len([name for name in by_teacher if name != "—"]),
            "rooms_used": len([name for name in by_room if name != "—"]),
            "departments": len([name for name in by_department if name != "—"]),
            "per_day": per_day,
            "per_ordinal": per_ordinal,
        },
    }
