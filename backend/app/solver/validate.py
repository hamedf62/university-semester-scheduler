"""تشخیص پیش از حل: چرا ممکن است جواب کامل نباشد؟"""

from dataclasses import dataclass

from app.solver.instance import Instance

BLOCKING = "blocking"
WARNING = "warning"


@dataclass(frozen=True)
class Problem:
    severity: str
    code: str
    message: str
    section_id: int | None = None


def validate(instance: Instance) -> list[Problem]:
    problems: list[Problem] = []
    slots_by_id = {slot.id: slot for slot in instance.slots}

    if not instance.slots:
        problems.append(Problem(BLOCKING, "no_slots", "هیچ بازهٔ زمانی تعریف نشده است."))
    if not instance.rooms:
        problems.append(Problem(BLOCKING, "no_rooms", "هیچ کلاسی تعریف نشده است."))
    if not instance.meetings:
        problems.append(Problem(BLOCKING, "no_sections", "هیچ گروه درسی برای برنامه‌ریزی وجود ندارد."))

    for meeting in instance.meetings:
        label = f"{meeting.course_name} - گروه {meeting.section_code}"
        if not meeting.allowed_slots:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_allowed_slot",
                    f"«{label}» هیچ بازهٔ مشترکی بین دسترسی استاد و روزهای مجاز گروه ندارد.",
                    meeting.section_id,
                )
            )
        if meeting.teacher_id is None:
            problems.append(
                Problem(BLOCKING, "no_teacher", f"«{label}» استاد ندارد.", meeting.section_id)
            )
        if not meeting.group_ids:
            problems.append(
                Problem(BLOCKING, "no_group", f"«{label}» به هیچ گروه دانشجویی متصل نیست.",
                        meeting.section_id)
            )
        capacity_ok = [
            room
            for room in instance.rooms
            if room.kind == meeting.room_kind and room.capacity >= meeting.population
        ]
        if not capacity_ok:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_room_capacity",
                    f"«{label}» با جمعیت {meeting.population} کلاس مناسب (نوع {meeting.room_kind}) ندارد.",
                    meeting.section_id,
                )
            )

    per_section: dict[int, list[int]] = {}
    for meeting in instance.meetings:
        per_section.setdefault(meeting.section_id, []).append(len(meeting.allowed_slots))
    for section_id, slot_counts in per_section.items():
        meetings_count = len(slot_counts)
        if meetings_count > 1:
            distinct_days = {
                slots_by_id[slot_id].day
                for meeting in instance.meetings
                if meeting.section_id == section_id
                for slot_id in meeting.allowed_slots
            }
            needed_days = (
                meetings_count
                if instance.max_sessions_per_day_per_section == 1
                else -(-meetings_count // instance.max_sessions_per_day_per_section)
            )
            if len(distinct_days) < needed_days:
                problems.append(
                    Problem(
                        WARNING,
                        "too_few_days",
                        f"گروه درسی {section_id} برای {meetings_count} جلسه فقط {len(distinct_days)} روز مجاز دارد.",
                        section_id,
                    )
                )
    return problems


def blocking_count(problems: list[Problem]) -> int:
    return sum(1 for problem in problems if problem.severity == BLOCKING)
