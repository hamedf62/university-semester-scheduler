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

    slots_by_id = {s.id: s for s in instance.slots}

    # 1) تعارض استاد
    for teacher_id in {m.teacher_id for m in instance.meetings if m.teacher_id is not None}:
        for slot in instance.slots:
            for week in instance.weeks:
                terms = [
                    x[(m.key, slot.id)]
                    for m in instance.meetings
                    if m.teacher_id == teacher_id and week in m.weeks and (m.key, slot.id) in x
                ]
                if len(terms) > 1:
                    model.Add(sum(terms) <= 1)

    # 2) تعارض گروه دانشجویی
    for group_id in sorted({g for m in instance.meetings for g in m.group_ids}):
        for slot in instance.slots:
            for week in instance.weeks:
                terms = [
                    x[(m.key, slot.id)]
                    for m in instance.meetings
                    if group_id in m.group_ids and week in m.weeks and (m.key, slot.id) in x
                ]
                if len(terms) > 1:
                    model.Add(sum(terms) <= 1)

    # 3) شرط هال برای ظرفیت/نوع کلاس.
    # آستانه‌ها باید شامل **جمعیت جلسات** هم باشند، نه فقط ظرفیت کلاس‌ها؛ وگرنه
    # اگر همهٔ جلسات کوچک‌تر از کوچک‌ترین کلاس باشند هیچ محدودیتی ساخته نمی‌شود
    # و چند کلاس همزمان در یک کلاس فیزیکی می‌نشیند.
    kinds = {r.kind for r in instance.rooms} | {m.room_kind for m in instance.meetings}
    for kind in kinds:
        thresholds = sorted(
            {r.capacity for r in instance.rooms if r.kind == kind}
            | {m.population for m in instance.meetings if m.room_kind == kind}
        )
        for slot in instance.slots:
            for week in instance.weeks:
                for threshold in thresholds:
                    available = [
                        r
                        for r in instance.rooms
                        if r.kind == kind
                        and r.capacity >= threshold
                        and slot.id not in r.unavailable_slots
                    ]
                    terms = [
                        x[(m.key, slot.id)]
                        for m in instance.meetings
                        if m.room_kind == kind
                        and m.population >= threshold
                        and week in m.weeks
                        and (m.key, slot.id) in x
                    ]
                    if terms:
                        model.Add(sum(terms) <= len(available))

    # 4) حداکثر جلسه در روز برای هر گروه درسی
    for section_id in {m.section_id for m in instance.meetings}:
        section_meetings = instance.meetings_of_section(section_id)
        for day in instance.days:
            terms = [
                x[(m.key, slot_id)]
                for m in section_meetings
                for slot_id in m.allowed_slots
                if slots_by_id[slot_id].day == day
            ]
            if terms:
                model.Add(sum(terms) <= instance.max_sessions_per_day_per_section)

    # 5) سقف جلسات هفتگی استاد
    for teacher_id, limit in instance.teacher_max_sessions.items():
        terms = [
            x[(m.key, slot_id)]
            for m in instance.meetings
            if m.teacher_id == teacher_id
            for slot_id in m.allowed_slots
        ]
        if terms:
            model.Add(sum(terms) <= limit)

    return ModelBundle(model=model, x=x, unassigned=unassigned)
