"""ساخت مدل CP-SAT: محدودیت‌های سخت."""

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from app.solver.instance import Instance


@dataclass
class ModelBundle:
    model: cp_model.CpModel
    x: dict
    unassigned: dict
    goals: list = field(default_factory=list)


def build_model(instance: Instance) -> ModelBundle:
    model = cp_model.CpModel()
    x: dict[tuple[str, int], cp_model.IntVar] = {}
    unassigned: dict[str, cp_model.IntVar] = {}

    for meeting in instance.meetings:
        unassigned[meeting.key] = model.NewBoolVar(f"u_{meeting.key}")
        for slot_id in meeting.allowed_slots:
            x[(meeting.key, slot_id)] = model.NewBoolVar(f"x_{meeting.key}_{slot_id}")
        model.Add(
            sum(x[(meeting.key, slot_id)] for slot_id in meeting.allowed_slots)
            + unassigned[meeting.key]
            == 1
        )

    slots_by_id = instance.slots_by_id

    # 1) تعارض استاد — یک جلسهٔ هر استاد در هر بازه/هفته.
    #    با ایندکس (استاد، بازه) ساخته می‌شود؛ پیمایش کامل جلسات برای هر
    #    استاد×بازه روی دادهٔ واقعی ~۳۰ میلیون گام بود.
    teacher_slot: dict[tuple, list] = {}
    for teacher_id, meetings in instance.meetings_by_teacher.items():
        if teacher_id is None:
            continue
        for meeting in meetings:
            for slot_id in meeting.allowed_slots:
                var = x.get((meeting.key, slot_id))
                if var is not None:
                    teacher_slot.setdefault((teacher_id, slot_id), []).append((meeting, var))
    for (teacher_id, slot_id), pairs in teacher_slot.items():
        if len(pairs) < 2:
            continue
        for week in instance.weeks:
            terms = [var for meeting, var in pairs if week in meeting.weeks]
            if len(terms) > 1:
                model.Add(sum(terms) <= 1)

    # 2) تعارض گروه دانشجویی
    group_slot: dict[tuple, list] = {}
    for group_id, meetings in instance.meetings_by_group.items():
        for meeting in meetings:
            for slot_id in meeting.allowed_slots:
                var = x.get((meeting.key, slot_id))
                if var is not None:
                    group_slot.setdefault((group_id, slot_id), []).append((meeting, var))
    for (group_id, slot_id), pairs in group_slot.items():
        if len(pairs) < 2:
            continue
        for week in instance.weeks:
            terms = [var for meeting, var in pairs if week in meeting.weeks]
            if len(terms) > 1:
                model.Add(sum(terms) <= 1)

    # 3) شرط هال برای ظرفیت/نوع کلاس.
    #    برای هر (بازه، هفته) و هر آستانهٔ جمعیت p: تعداد جلسات با جمعیت ≥ p
    #    نمی‌تواند از تعداد کلاس‌های آزاد با ظرفیت ≥ p بیشتر باشد. آستانه‌ها
    #    جمعیت واقعی جلسات‌اند (نه فقط ظرفیت کلاس‌ها) — همان رگرسیونی که
    #    اجازه می‌داد دو کلاس هم‌زمان در یک کلاس فیزیکی بنشینند.
    for kind, meetings_kind in instance.meetings_by_kind.items():
        rooms_kind = [room for room in instance.rooms if room.kind == kind]
        populations = sorted({meeting.population for meeting in meetings_kind})
        if not rooms_kind or not populations:
            continue
        by_slot: dict[int, list] = {}
        for meeting in meetings_kind:
            for slot_id in meeting.allowed_slots:
                var = x.get((meeting.key, slot_id))
                if var is not None:
                    by_slot.setdefault(slot_id, []).append((meeting, var))
        for slot in instance.slots:
            pairs = by_slot.get(slot.id)
            if not pairs:
                continue
            free_rooms = {
                population: sum(
                    1
                    for room in rooms_kind
                    if room.capacity >= population and slot.id not in room.unavailable_slots
                )
                for population in populations
            }
            pairs.sort(key=lambda item: -item[0].population)
            grouped: dict[int, list] = {}
            for meeting, var in pairs:
                grouped.setdefault(meeting.population, []).append((meeting, var))
            cumulative: dict[int, list] = {week: [] for week in instance.weeks}
            for population in sorted(grouped, reverse=True):
                for week in instance.weeks:
                    cumulative[week].extend(
                        var for meeting, var in grouped[population] if week in meeting.weeks
                    )
                    model.Add(sum(cumulative[week]) <= free_rooms[population])

    # 4) حداکثر جلسه در روز برای هر گروه درسی
    for section_id, section_meetings in instance.meetings_by_section.items():
        for day, day_slots in instance.slots_by_day.items():
            day_ids = {slot.id for slot in day_slots}
            terms = [
                x[(meeting.key, slot_id)]
                for meeting in section_meetings
                for slot_id in meeting.allowed_slots
                if slot_id in day_ids
            ]
            if terms:
                model.Add(sum(terms) <= instance.max_sessions_per_day_per_section)

    # 5) سقف جلسات هفتگی استاد
    for teacher_id, limit in instance.teacher_max_sessions.items():
        for week in instance.weeks:
            terms = [
                x[(meeting.key, slot_id)]
                for meeting in instance.meetings_by_teacher.get(teacher_id, ())
                if week in meeting.weeks
                for slot_id in meeting.allowed_slots
            ]
            if terms:
                model.Add(sum(terms) <= limit)

    return ModelBundle(model=model, x=x, unassigned=unassigned)