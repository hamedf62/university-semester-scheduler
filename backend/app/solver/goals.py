"""اهداف GP. ترتیب اجرا از `enabled` می‌آید، نه از ترتیب بلوک‌های کد."""

from ortools.sat.python import cp_model

from app.solver.instance import Instance
from app.solver.model import ModelBundle

#: جریمهٔ هر بازه بر اساس مقطع. عدد کمتر = مطلوب‌تر.
DEGREE_SLOT_PENALTY = {
    "bachelor": {0: 0, 1: 0, 3: 1, 4: 2, 5: 3, 2: 9},
    "associate": {0: 0, 1: 0, 3: 1, 4: 2, 5: 3, 2: 9},
    "master": {4: 0, 5: 0, 3: 1, 0: 3, 1: 3, 2: 9},
    "phd": {4: 0, 5: 0, 3: 1, 0: 3, 1: 3, 2: 9},
}

#: هفت سطح، از قوی‌ترین.
DEFAULT_ORDER = [
    "unassigned",
    "teacher_gap",
    "noon",
    "student_days",
    "student_day_gaps",
    "slot_preference",
    "student_gap",
    "teacher_days",
]


def _or_var(model, name, lits):
    v = model.NewBoolVar(name)
    if not lits:
        model.Add(v == 0)
        return v
    for lit in lits:
        model.AddImplication(lit, v)
    model.Add(v <= sum(lits))
    return v


def _presence(model, name, terms):
    return _or_var(model, name, terms)


def _vars_by_slot(meetings, day_slots, x):
    """(weeks, var) هر جلسه را به بازهٔ روزش نسبت می‌دهد.

    یک بار برای هر (استاد/گروه، روز) ساخته می‌شود تا سطح‌های هدف روی دادهٔ
    واقعی به پیمایش کامل جلسات × بازه × هفته نیاز نداشته باشند.
    """
    day_ids = {slot.id for slot in day_slots}
    per_slot: dict[int, list] = {slot.id: [] for slot in day_slots}
    for meeting in meetings:
        for slot_id in meeting.allowed_slots:
            if slot_id not in day_ids:
                continue
            var = x.get((meeting.key, slot_id))
            if var is not None:
                per_slot[slot_id].append((meeting.weeks, var))
    return per_slot


def _busy_maps(model, per_slot, day_slots, week, tag):
    busy = {}
    for slot in day_slots:
        terms = [var for weeks, var in per_slot.get(slot.id, ()) if week in weeks]
        v = model.NewBoolVar(f"busy_{tag}_{slot.id}_{week}")
        if terms:
            model.Add(v == sum(terms))
        else:
            model.Add(v == 0)
        busy[slot.id] = v
    return busy


def _gap_terms(model, busy, day_slots, tag):
    """(weight, idle_var) برای بازه‌های خالی میان اولین و آخرین کلاس.

    گرید کامل روز استفاده می‌شود، نه فقط بازه‌های مجاز؛ وگرنه بازهٔ خالیِ
    «غیرمجاز» به‌عنوان شکاف شمرده نمی‌شود.
    """
    ordered = sorted(day_slots, key=lambda s: s.ordinal)
    n = len(ordered)
    out = []
    for k in range(n):
        before = _or_var(model, f"b_{tag}_{k}", [busy[ordered[j].id] for j in range(k)])
        after = _or_var(model, f"a_{tag}_{k}", [busy[ordered[j].id] for j in range(k + 1, n)])
        b = busy[ordered[k].id]
        idle = model.NewBoolVar(f"i_{tag}_{k}")
        model.Add(idle <= before)
        model.Add(idle <= after)
        model.Add(idle <= 1 - b)
        model.Add(idle >= before + after - b - 1)
        out.append((ordered[k].weight, idle))
    return out


def _group_day_vars(model, instance: Instance, group_id: int, meetings, x, tag: str) -> dict[int, cp_model.IntVar]:
    """متغیر بولی حضور گروه دانشجویی در هر روز هفته."""
    day_vars: dict[int, cp_model.IntVar] = {}
    for day, day_slots in instance.slots_by_day.items():
        per_slot = _vars_by_slot(meetings, day_slots, x)
        per_week = []
        for week in instance.weeks:
            terms = [
                var
                for slot in day_slots
                for weeks, var in per_slot.get(slot.id, ())
                if week in weeks
            ]
            if terms:
                per_week.append(_presence(model, f"{tag}p_{group_id}_{day}_{week}", terms))
        if per_week:
            day_vars[day] = _presence(model, f"{tag}d_{group_id}_{day}", per_week)
    return day_vars


def add_goal(instance: Instance, bundle: ModelBundle, name: str) -> cp_model.LinearExpr | int:
    """فقط یک سطح را می‌سازد و عبارت هدفش را برمی‌گرداند.

    تنبل ساختن عمدی است: ساخت هم‌زمان هفت سطح روی دادهٔ کل دانشگاه
    ~۹۰۰ هزار قید می‌سازد که بیشترشان در سطح اول لازم نیستند و همان
    سطح اول را از بودجهٔ زمانی بیرون می‌اندازند.
    """
    model = bundle.model
    x = bundle.x
    slots_by_id = instance.slots_by_id

    if name == "unassigned":
        return sum(bundle.unassigned.values())

    if name == "noon":
        noon_slots = {s.id for s in instance.slots if s.ordinal == instance.noon_ordinal}
        total = [
            var
            for meeting in instance.meetings
            for slot_id in meeting.allowed_slots
            if slot_id in noon_slots
            for var in (x.get((meeting.key, slot_id)),)
            if var is not None
        ]
        return sum(total) if total else 0

    if name == "slot_preference":
        total = []
        for meeting in instance.meetings:
            penalty = DEGREE_SLOT_PENALTY.get(meeting.degree, DEGREE_SLOT_PENALTY["bachelor"])
            for slot_id in meeting.allowed_slots:
                var = x.get((meeting.key, slot_id))
                if var is None:
                    continue
                weight = penalty.get(slots_by_id[slot_id].ordinal, 5)
                if weight:
                    total.append(weight * var)
        return sum(total) if total else 0

    if name == "teacher_gap":
        total = []
        for teacher_id, meetings in instance.meetings_by_teacher.items():
            if teacher_id is None:
                continue
            for day, day_slots in instance.slots_by_day.items():
                per_slot = _vars_by_slot(meetings, day_slots, x)
                for week in instance.weeks:
                    tag = f"t{teacher_id}_{day}_{week}"
                    busy = _busy_maps(model, per_slot, day_slots, week, tag)
                    for weight, idle in _gap_terms(model, busy, day_slots, f"tg{tag}"):
                        total.append(weight * idle)
        return sum(total) if total else 0

    if name == "student_days":
        total = []
        for group_id, meetings in instance.meetings_by_group.items():
            population = instance.group_population.get(group_id, 1)
            day_vars = _group_day_vars(model, instance, group_id, meetings, x, "g")
            for v in day_vars.values():
                total.append(population * v)
        return sum(total) if total else 0

    if name == "student_day_gaps":
        total = []
        for group_id, meetings in instance.meetings_by_group.items():
            population = instance.group_population.get(group_id, 1)
            day_vars = _group_day_vars(model, instance, group_id, meetings, x, "sdg")
            ordered_days = sorted(day_vars)
            if len(ordered_days) < 3:
                continue
            for k in range(1, len(ordered_days) - 1):
                before = _or_var(
                    model, f"sdb_{group_id}_{k}", [day_vars[ordered_days[j]] for j in range(k)]
                )
                after = _or_var(
                    model,
                    f"sda_{group_id}_{k}",
                    [day_vars[ordered_days[j]] for j in range(k + 1, len(ordered_days))],
                )
                d_var = day_vars[ordered_days[k]]
                idle_day = model.NewBoolVar(f"sdi_{group_id}_{k}")
                model.Add(idle_day <= before)
                model.Add(idle_day <= after)
                model.Add(idle_day <= 1 - d_var)
                model.Add(idle_day >= before + after - d_var - 1)
                total.append(population * idle_day)
        return sum(total) if total else 0

    if name == "student_gap":
        total = []
        for group_id, meetings in instance.meetings_by_group.items():
            population = instance.group_population.get(group_id, 1)
            for day, day_slots in instance.slots_by_day.items():
                per_slot = _vars_by_slot(meetings, day_slots, x)
                for week in instance.weeks:
                    tag = f"g{group_id}_{day}_{week}"
                    busy = _busy_maps(model, per_slot, day_slots, week, tag)
                    for weight, idle in _gap_terms(model, busy, day_slots, f"sg{tag}"):
                        total.append(population * weight * idle)
        return sum(total) if total else 0

    if name == "teacher_days":
        total = []
        for teacher_id, meetings in instance.meetings_by_teacher.items():
            if teacher_id is None:
                continue
            for day, day_slots in instance.slots_by_day.items():
                per_slot = _vars_by_slot(meetings, day_slots, x)
                per_week = []
                for week in instance.weeks:
                    terms = [
                        var
                        for slot in day_slots
                        for weeks, var in per_slot.get(slot.id, ())
                        if week in weeks
                    ]
                    if terms:
                        per_week.append(_presence(model, f"tp_{teacher_id}_{day}_{week}", terms))
                if per_week:
                    total.append(_presence(model, f"td_{teacher_id}_{day}", per_week))
        return sum(total) if total else 0

    raise ValueError(f"هدف ناشناخته: {name}")


def add_goals(instance: Instance, bundle: ModelBundle, enabled: list[str] | None = None) -> None:
    """همهٔ سطوح را یک‌جا می‌سازد. برای تست و تحلیل؛ حل واقعی تنبل می‌سازد."""
    enabled = enabled or DEFAULT_ORDER
    for name in enabled:
        bundle.goals.append((name, add_goal(instance, bundle, name)))


def goal_value(instance: Instance, name: str, placements: dict[str, int]) -> int:
    """مقدار هر سطح برای یک تخصیص مشخص، بدون مدل CP-SAT.

    سه کاربرد دارد: مبنای قید «از این بدتر نشو» پیش از هر سطح، تست
    هم‌خوانی فرمول مدل با فرمول پایتون، و گزارش بدون حل دوباره.
    """
    if name == "unassigned":
        return sum(1 for meeting in instance.meetings if meeting.key not in placements)

    if name == "noon":
        return sum(
            1
            for slot_id in placements.values()
            if instance.slots_by_id[slot_id].ordinal == instance.noon_ordinal
        )

    if name == "slot_preference":
        total = 0
        for meeting in instance.meetings:
            slot_id = placements.get(meeting.key)
            if slot_id is None:
                continue
            penalty = DEGREE_SLOT_PENALTY.get(meeting.degree, DEGREE_SLOT_PENALTY["bachelor"])
            total += penalty.get(instance.slots_by_id[slot_id].ordinal, 5)
        return total

    if name in ("teacher_gap", "student_gap"):
        if name == "teacher_gap":
            scopes = [
                (meetings, 1) for key, meetings in instance.meetings_by_teacher.items() if key is not None
            ]
        else:
            scopes = [
                (meetings, instance.group_population.get(key, 1))
                for key, meetings in instance.meetings_by_group.items()
            ]
        total = 0
        for meetings, population in scopes:
            total += population * _gap_value(instance, meetings, placements)
        return total

    if name in ("teacher_days", "student_days"):
        if name == "teacher_days":
            scopes = [
                (meetings, 1) for key, meetings in instance.meetings_by_teacher.items() if key is not None
            ]
        else:
            scopes = [
                (meetings, instance.group_population.get(key, 1))
                for key, meetings in instance.meetings_by_group.items()
            ]
        total = 0
        for meetings, population in scopes:
            days = set()
            for meeting in meetings:
                slot_id = placements.get(meeting.key)
                if slot_id is not None:
                    days.add(instance.slots_by_id[slot_id].day)
            total += population * len(days)
        return total

    if name == "student_day_gaps":
        ordered_days = sorted(instance.slots_by_day)
        total = 0
        for group_id, meetings in instance.meetings_by_group.items():
            population = instance.group_population.get(group_id, 1)
            days = set()
            for meeting in meetings:
                slot_id = placements.get(meeting.key)
                if slot_id is not None:
                    days.add(instance.slots_by_id[slot_id].day)
            if len(days) >= 2:
                low, high = min(days), max(days)
                gap_days = sum(1 for d in ordered_days if low < d < high and d not in days)
                total += population * gap_days
        return total

    raise ValueError(f"هدف ناشناخته: {name}")


def _gap_value(instance: Instance, meetings, placements: dict[str, int]) -> int:
    """مجموع وزن بازه‌های خالی میان اولین و آخرین کلاس هر روز/هفته."""
    ordinals_by_day: dict[tuple[int, int], set[int]] = {}
    weight = {slot.ordinal: slot.weight for slot in instance.slots}
    for meeting in meetings:
        slot_id = placements.get(meeting.key)
        if slot_id is None:
            continue
        slot = instance.slots_by_id[slot_id]
        for week in meeting.weeks:
            ordinals_by_day.setdefault((slot.day, week), set()).add(slot.ordinal)
    total = 0
    for ordinals in ordinals_by_day.values():
        for ordinal in range(min(ordinals) + 1, max(ordinals)):
            if ordinal not in ordinals:
                total += weight.get(ordinal, 1)
    return total