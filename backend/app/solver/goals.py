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


def _busy_maps(model, instance, bundle, day_slots, week, predicate, tag, slots_by_id):
    busy = {}
    for slot in day_slots:
        terms = [
            bundle.x[(m.key, slot.id)]
            for m in instance.meetings
            if week in m.weeks and (m.key, slot.id) in bundle.x and predicate(m)
        ]
        v = model.NewBoolVar(f"busy_{tag}_{slot.id}_{week}")
        if terms:
            model.Add(v == sum(terms))
        else:
            model.Add(v == 0)
        busy[slot.id] = v
    return busy


def _gap_terms(model, instance, busy, day_slots, week, tag):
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


def add_goal(instance: Instance, bundle: ModelBundle, name: str) -> cp_model.LinearExpr | int:
    """فقط یک سطح را می‌سازد و عبارت هدفش را برمی‌گرداند.

    تنبل ساختن عمدی است: ساخت هم‌زمان هفت سطح روی دادهٔ کل دانشگاه
    ~۹۰۰ هزار قید می‌سازد که بیشترشان در سطح اول لازم نیستند و همان
    سطح اول را از بودجهٔ زمانی بیرون می‌اندازند.
    """
    model = bundle.model
    slots_by_id = {slot.id: slot for slot in instance.slots}
    days = instance.days
    group_ids = sorted({gid for m in instance.meetings for gid in m.group_ids})
    teacher_ids = sorted({m.teacher_id for m in instance.meetings if m.teacher_id})

    if name == "unassigned":
        return sum(bundle.unassigned.values())

    if name == "noon":
        noon_slots = {s.id for s in instance.slots if s.ordinal == instance.noon_ordinal}
        total = [
            bundle.x[(m.key, slot_id)]
            for m in instance.meetings
            for slot_id in m.allowed_slots
            if slot_id in noon_slots and (m.key, slot_id) in bundle.x
        ]
        return sum(total) if total else 0

    if name == "slot_preference":
        total = []
        for m in instance.meetings:
            penalty = DEGREE_SLOT_PENALTY.get(m.degree, DEGREE_SLOT_PENALTY["bachelor"])
            for slot_id in m.allowed_slots:
                var = bundle.x.get((m.key, slot_id))
                if var is None:
                    continue
                weight = penalty.get(slots_by_id[slot_id].ordinal, 5)
                if weight:
                    total.append(weight * var)
        return sum(total) if total else 0

    if name == "teacher_gap":
        total = []
        for teacher_id in teacher_ids:
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_maps(
                        model, instance, bundle, day_slots, week,
                        lambda m, t=teacher_id: m.teacher_id == t,
                        f"t{teacher_id}_{day}_{week}", slots_by_id,
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"tg{teacher_id}_{day}_{week}"
                    ):
                        total.append(weight * idle)
        return sum(total) if total else 0

    if name == "student_days":
        total = []
        for group_id in group_ids:
            population = instance.group_population.get(group_id, 1)
            for day in days:
                per_week = []
                for week in instance.weeks:
                    terms = [
                        bundle.x[(m.key, slot_id)]
                        for m in instance.meetings
                        if group_id in m.group_ids and week in m.weeks
                        for slot_id in m.allowed_slots
                        if slots_by_id[slot_id].day == day and (m.key, slot_id) in bundle.x
                    ]
                    if terms:
                        per_week.append(_presence(model, f"gp_{group_id}_{day}_{week}", terms))
                if per_week:
                    total.append(population * _presence(model, f"gd_{group_id}_{day}", per_week))
        return sum(total) if total else 0

    if name == "student_gap":
        total = []
        for group_id in group_ids:
            population = instance.group_population.get(group_id, 1)
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_maps(
                        model, instance, bundle, day_slots, week,
                        lambda m, g=group_id: g in m.group_ids,
                        f"g{group_id}_{day}_{week}", slots_by_id,
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"sg{group_id}_{day}_{week}"
                    ):
                        total.append(population * weight * idle)
        return sum(total) if total else 0

    if name == "teacher_days":
        total = []
        for teacher_id in teacher_ids:
            for day in days:
                per_week = []
                for week in instance.weeks:
                    terms = [
                        bundle.x[(m.key, slot_id)]
                        for m in instance.meetings
                        if m.teacher_id == teacher_id and week in m.weeks
                        for slot_id in m.allowed_slots
                        if slots_by_id[slot_id].day == day and (m.key, slot_id) in bundle.x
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
