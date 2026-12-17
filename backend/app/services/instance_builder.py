"""ساخت Instance از دیتابیس. تنها لایه‌ای که SQL می‌بیند."""

import math

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    ClassroomUnavailability,
    Course,
    ProjectTeacher,
    Section,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
    TimeSlot,
)
from app.models.enums import RoomType
from app.services.effective_kind import effective_room_kind, offering_kinds
from app.services.patterns import meeting_weeks
from app.services.term_data import active_classrooms, group_populations
from app.solver.instance import Instance, Meeting, Room, Slot


async def build_instance(session: AsyncSession, project_id: int) -> Instance:
    slots = list(
        (await session.execute(select(TimeSlot).order_by(TimeSlot.day_of_week, TimeSlot.ordinal)))
        .scalars()
        .all()
    )
    rooms = await active_classrooms(session, project_id)
    term_kinds = await offering_kinds(session, project_id)
    sections = list(
        (
            await session.execute(
                select(Section)
                .where(Section.project_id == project_id)
                .where(Section.is_schedulable.is_(True))
                .options(selectinload(Section.groups))
            )
        )
        .scalars()
        .all()
    )
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teachers = {t.id: t for t in (await session.execute(select(Teacher))).scalars().all()}
    groups = {g.id: g for g in (await session.execute(select(StudentGroup))).scalars().all()}
    programs_degree = {}

    from app.models import Program

    for program in (await session.execute(select(Program))).scalars().all():
        programs_degree[program.id] = program.degree.value if hasattr(program.degree, "value") else str(program.degree)

    availability_rows = (
        (
            await session.execute(
                select(TeacherAvailability).where(TeacherAvailability.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    windows: dict[int, list] = {}
    for row in availability_rows:
        windows.setdefault(row.teacher_id, []).append(row)

    # قابلیت تدریس و سقف جلسهٔ همین ترم: پیش‌بینی باید دقیقاً همان چیزی را
    # ببیند که در صفحهٔ اساتید و «اساتید این ترم» ثبت شده است.
    qualified = {
        (link.teacher_id, link.course_id)
        for link in (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == project_id)
            )
        ).scalars().all()
    }
    term_settings = {
        row.teacher_id: row.max_sessions_per_week
        for row in (
            await session.execute(
                select(ProjectTeacher).where(ProjectTeacher.project_id == project_id)
            )
        )
        .scalars()
        .all()
    }

    unavailable_rows = (await session.execute(select(ClassroomUnavailability))).scalars().all()
    unavailable: dict[int, set] = {}
    for row in unavailable_rows:
        unavailable.setdefault(row.classroom_id, set()).add(row.timeslot_id)

    # گروه‌هایی که بین چند زیرگروه تقسیم شده‌اند روی برش‌های اتمی LCM نگاشت می‌شوند
    # تا دو زیرگروه تداخل کاذب نداشته باشند، ولی دروس مشترک کل ورودی با همهٔ زیرگروه‌ها قفل شوند.
    group_split_counts: dict[int, set[int]] = {}
    for section in sections:
        for link in section.groups:
            if link.subgroup_index > 0 and link.subgroup_count > 1:
                group_split_counts.setdefault(link.group_id, set()).add(link.subgroup_count)
    group_lcm = {gid: math.lcm(*counts) for gid, counts in group_split_counts.items()}

    raw_group_pop = await group_populations(session, project_id)
    solver_group_pop = dict(raw_group_pop)
    for gid, lcm_val in group_lcm.items():
        total_pop = max(1, raw_group_pop.get(gid, 1))
        base, rem = divmod(total_pop, lcm_val)
        for u in range(lcm_val):
            solver_group_pop[-(gid * 10000 + u)] = max(1, base + (1 if u < rem else 0))

    meetings = []
    for section in sections:
        course = courses.get(section.course_id)
        if course is None:
            continue
        teacher = teachers.get(section.teacher_id) if section.teacher_id else None
        room_kind = effective_room_kind(
            section.required_room_type, term_kinds.get(course.id), course.required_room_type
        )
        raw_group_ids = tuple(link.group_id for link in section.groups)
        group_list = [groups[gid] for gid in raw_group_ids if gid in groups]
        conflict_ids: list[int] = []
        label_names: list[str] = []
        for link in section.groups:
            group_obj = groups.get(link.group_id)
            if group_obj is not None:
                if link.subgroup_index > 0 and link.subgroup_count > 1:
                    label_names.append(f"{group_obj.name} ({link.subgroup_index}/{link.subgroup_count})")
                else:
                    label_names.append(group_obj.name)
            lcm_val = group_lcm.get(link.group_id)
            if not lcm_val:
                conflict_ids.append(link.group_id)
            elif link.subgroup_index > 0 and link.subgroup_count > 1:
                span = lcm_val // link.subgroup_count
                start_u = (link.subgroup_index - 1) * span
                for u in range(start_u, start_u + span):
                    conflict_ids.append(-(link.group_id * 10000 + u))
            else:
                for u in range(lcm_val):
                    conflict_ids.append(-(link.group_id * 10000 + u))

        allowed_days = _allowed_days(group_list)
        allowed_slots = _allowed_slots(slots, windows.get(section.teacher_id, []), allowed_days)
        degree = "bachelor"
        if group_list:
            program_id = group_list[0].program_id
            degree = programs_degree.get(program_id, "bachelor")

        pattern = meeting_weeks(
            course.units, section.meetings_override, section.week_parity
        )

        for meeting_index, meet_weeks in enumerate(pattern):
            meetings.append(
                Meeting(
                    key=f"{section.id}#{meeting_index}",
                    section_id=section.id,
                    meeting_index=meeting_index,
                    course_id=course.id,
                    course_name=course.name,
                    section_code=section.code,
                    teacher_id=section.teacher_id,
                    teacher_name=teacher.name if teacher else "",
                    room_kind=room_kind,
                    population=section.population,
                    group_ids=tuple(dict.fromkeys(conflict_ids)),
                    group_names=tuple(label_names),
                    allowed_slots=tuple(dict.fromkeys(allowed_slots)),
                    weeks=tuple(meet_weeks),
                    degree=degree,
                    teacher_qualified=(section.teacher_id, course.id) in qualified
                    if section.teacher_id
                    else True,
                    teacher_has_windows=bool(windows.get(section.teacher_id or 0)),
                    teacher_inactive=bool(teacher is not None and not teacher.is_active),
                )
            )

    return Instance(
        meetings=tuple(meetings),
        slots=tuple(
            Slot(id=s.id, day=s.day_of_week, ordinal=s.ordinal, weight=s.weight) for s in slots
        ),
        rooms=tuple(
            Room(
                id=r.id,
                code=r.code,
                kind=r.type.value if isinstance(r.type, RoomType) else str(r.type),
                capacity=r.capacity,
                unavailable_slots=frozenset(unavailable.get(r.id, set())),
            )
            for r in rooms
        ),
        teacher_max_sessions={
            t.id: (term_settings.get(t.id) or t.max_sessions_per_week) for t in teachers.values()
        },
        group_population=solver_group_pop,
    )


def _allowed_days(group_list) -> set | None:
    restricted = [g for g in group_list if g.allowed_days]
    if not restricted:
        return None
    sets = [{int(d) for d in g.allowed_days.split(",") if d.strip()} for g in restricted]
    return set.intersection(*sets)


def _allowed_slots(slots, windows, allowed_days):
    if not windows:
        return []
    allowed = []
    for slot in slots:
        if allowed_days is not None and slot.day_of_week not in allowed_days:
            continue
        if not any(
            w.day_of_week == slot.day_of_week
            and w.start_ordinal <= slot.ordinal <= w.end_ordinal
            for w in windows
        ):
            continue
        allowed.append(slot.id)
    return allowed
