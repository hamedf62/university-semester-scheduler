"""تشخیص پیش از حل: چرا ممکن است جواب کامل نباشد؟

خروجی تجمیع می‌شود. روی دادهٔ واقعی هر جلسه یک هشدار «گروه دانشجویی
ندارد» می‌داد و ۱٬۴۰۳ ردیف یکسان، فهرست را بی‌مصرف می‌کرد؛ حالا هر کد
یک ردیف با تعداد و نمونه است.
"""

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
    count: int = 1


def _summarise(items: list[Problem]) -> str:
    if len(items) == 1:
        return items[0].message
    return f"{len(items)} مورد — نمونه: {items[0].message}"


def validate(instance: Instance) -> list[Problem]:
    buckets: dict[tuple[str, str], list[Problem]] = {}

    def add(severity: str, code: str, message: str, section_id: int | None = None) -> None:
        buckets.setdefault((severity, code), []).append(
            Problem(severity, code, message, section_id)
        )

    slots_by_id = {slot.id: slot for slot in instance.slots}

    if not instance.slots:
        add(BLOCKING, "no_slots", "هیچ بازهٔ زمانی تعریف نشده است.")
    if not instance.rooms:
        add(BLOCKING, "no_rooms", "هیچ کلاسی تعریف نشده است.")
    if not instance.meetings:
        add(BLOCKING, "no_sections", "هیچ گروه درسی برای برنامه‌ریزی وجود ندارد.")

    for meeting in instance.meetings:
        label = f"{meeting.course_name} - گروه {meeting.section_code}"
        if not meeting.allowed_slots:
            add(
                BLOCKING,
                "no_allowed_slot",
                f"«{label}» هیچ بازهٔ مشترکی بین دسترسی استاد و روزهای مجاز گروه ندارد.",
                meeting.section_id,
            )
        if meeting.teacher_id is None:
            add(
                BLOCKING,
                "no_teacher",
                f"«{label}» استاد ندارد؛ تا استاد انتخاب نشود برنامه‌ریزی ممکن نیست.",
                meeting.section_id,
            )
        else:
            if not meeting.teacher_qualified:
                add(
                    BLOCKING,
                    "teacher_not_qualified",
                    f"«{label}» استادش برای این درس تعریف نشده است؛ در صفحهٔ اساتید دروس او را ثبت کنید.",
                    meeting.section_id,
                )
            if not meeting.teacher_has_windows:
                add(
                    BLOCKING,
                    "no_teacher_hours",
                    f"«{label}» استادش در این ترم ساعت حضور ندارد؛ پیش از برنامه‌ریزی ساعت‌های او را وارد کنید.",
                    meeting.section_id,
                )
            if meeting.teacher_inactive:
                add(
                    WARNING,
                    "teacher_inactive",
                    f"«{label}» استادش در سامانه غیرفعال است (در آخرین دریافت گلستان نیامده)؛ "
                    "اگر هنوز تدریس می‌کند او را در صفحهٔ اساتید فعال کنید.",
                    meeting.section_id,
                )
        if not meeting.group_ids:
            add(
                WARNING,
                "no_group",
                f"«{label}» به گروه دانشجویی متصل نیست؛ تعارض دانشجو برای آن اعمال نمی‌شود.",
                meeting.section_id,
            )
        capacity_ok = [
            room
            for room in instance.rooms
            if room.kind == meeting.room_kind and room.capacity >= meeting.population
        ]
        if not capacity_ok:
            add(
                BLOCKING,
                "no_room_capacity",
                f"«{label}» با جمعیت {meeting.population} کلاس مناسب (نوع {meeting.room_kind}) ندارد.",
                meeting.section_id,
            )
        elif meeting.allowed_slots and not any(
            slot not in room.unavailable_slots for room in capacity_ok for slot in meeting.allowed_slots
        ):
            add(BLOCKING, 'no_available_room_slot',
                f'«{label}» در بازه‌های مجاز هیچ کلاس مناسبی باز ندارد.', meeting.section_id)

    per_section: dict[int, list[int]] = {}
    days_by_section: dict[int, set] = {}
    for meeting in instance.meetings:
        per_section.setdefault(meeting.section_id, []).append(len(meeting.allowed_slots))
        days_by_section.setdefault(meeting.section_id, set()).update(
            slots_by_id[slot_id].day for slot_id in meeting.allowed_slots
        )
    for section_id, slot_counts in per_section.items():
        meetings_count = len(slot_counts)
        if meetings_count > 1:
            distinct_days = days_by_section.get(section_id, set())
            needed_days = (
                meetings_count
                if instance.max_sessions_per_day_per_section == 1
                else -(-meetings_count // instance.max_sessions_per_day_per_section)
            )
            if len(distinct_days) < needed_days:
                add(
                    WARNING,
                    "too_few_days",
                    f"گروه درسی {section_id} برای {meetings_count} جلسه فقط "
                    f"{len(distinct_days)} روز مجاز دارد.",
                    section_id,
                )

    return [
        Problem(severity, code, _summarise(items), items[0].section_id, len(items))
        for (severity, code), items in buckets.items()
    ]


def blocking_count(problems: list[Problem]) -> int:
    return sum(problem.count for problem in problems if problem.severity == BLOCKING)