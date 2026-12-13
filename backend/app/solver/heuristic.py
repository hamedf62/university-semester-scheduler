"""جواب اولیهٔ حریصانه برای گرم‌کردن حل‌کننده.

CP-SAT روی ۱٬۴۰۳ جلسه و ۳۶ بازه، بدون نقطهٔ شروع، سطح اول را در بودجهٔ
۳۰ ثانیه‌ای پیدا نمی‌کرد؛ با همین جواب به‌عنوان hint، سطح اول تقریباً
بلافاصله حل می‌شود و بودجه صرف بهینه‌سازی سطوح بعدی می‌شود.

قیود رعایت‌شده: تعارض استاد (به تفکیک هفته)، یک جلسه در روز برای هر گروه
درسی، ظرفیت و نوع کلاس. اگر جلسه‌ای جا نشود، اصلاً در خروجی نمی‌آید تا
hint ناممکن ساخته نشود.
"""

from __future__ import annotations

import random
from collections import defaultdict

from app.solver.goals import DEGREE_SLOT_PENALTY
from app.solver.instance import Instance


def greedy_solution(instance: Instance, seed: int = 42) -> dict[str, int]:
    """نگاشت جلسه → بازه؛ فقط جلسه‌هایی که واقعاً جا داده شدند."""
    rng = random.Random(seed)
    slots = sorted(instance.slots, key=lambda s: (s.day, s.ordinal))

    free: dict[tuple[int, int, str], list[int]] = {}
    for slot in slots:
        for week in instance.weeks:
            for kind in {room.kind for room in instance.rooms}:
                free[(slot.id, week, kind)] = sorted(
                    room.capacity for room in instance.rooms if room.kind == kind and slot.id not in room.unavailable_slots
                )

    teacher_busy: set[tuple[int, int, int]] = set()
    section_days = defaultdict(int)
    group_busy = set()
    teacher_load = defaultdict(int)
    teacher_slots: dict[int, list[int]] = defaultdict(list)
    ordinals = {slot.id: (slot.day, slot.ordinal) for slot in slots}
    placements: dict[str, int] = {}

    meetings = sorted(
        instance.meetings,
        key=lambda m: (
            -len(m.weeks),
            -m.population,
            -len(instance.meetings_by_teacher.get(m.teacher_id, ())),
            m.course_name,
        ),
    )
    for meeting in meetings:
        limit = instance.teacher_max_sessions.get(meeting.teacher_id)
        if limit is not None and any(teacher_load[meeting.teacher_id, w] >= limit for w in meeting.weeks):
            continue
        penalty = DEGREE_SLOT_PENALTY.get(meeting.degree, DEGREE_SLOT_PENALTY["bachelor"])
        best = None
        best_score = None
        best_capacity = None
        candidates = [s for s in slots if s.id in meeting.allowed_slots]
        rng.shuffle(candidates)
        for slot in candidates:
            if meeting.teacher_id is not None and any(
                (meeting.teacher_id, slot.id, week) in teacher_busy for week in meeting.weeks
            ):
                continue
            if any((g, slot.id, w) in group_busy for g in meeting.group_ids for w in meeting.weeks):
                continue
            if section_days[(meeting.section_id, slot.day)] >= instance.max_sessions_per_day_per_section:
                continue

            capacity = None
            rooms_ok = True
            for week in meeting.weeks:
                pool = free.get((slot.id, week, meeting.room_kind), ())
                fitting = [cap for cap in pool if cap >= meeting.population]
                if not fitting:
                    rooms_ok = False
                    break
                smallest = min(fitting)
                capacity = smallest if capacity is None else min(capacity, smallest)
            if not rooms_ok:
                continue

            score = penalty.get(slot.ordinal, 5)
            score += capacity - meeting.population
            score += _gap_penalty(teacher_slots.get(meeting.teacher_id or -1, []), slot, ordinals)
            if best_score is None or score < best_score:
                best, best_score, best_capacity = slot, score, capacity

        if best is None:
            continue

        placements[meeting.key] = best.id
        section_days[(meeting.section_id, best.day)] += 1
        group_busy.update((g, best.id, w) for g in meeting.group_ids for w in meeting.weeks)
        if meeting.teacher_id is not None:
            for week in meeting.weeks:
                teacher_load[meeting.teacher_id, week] += 1
                teacher_busy.add((meeting.teacher_id, best.id, week))
            teacher_slots[meeting.teacher_id].append(best.id)
        capacity = int(best_capacity or 0)
        for week in meeting.weeks:
            pool = free[(best.id, week, meeting.room_kind)]
            pool.remove(capacity)
    return placements


def _gap_penalty(existing: list[int], slot, ordinals: dict[int, tuple[int, int]]) -> int:
    if not existing:
        return 0
    same_day = [ordinals[other][1] for other in existing if ordinals[other][0] == slot.day]
    if not same_day:
        return 0
    distance = min(abs(slot.ordinal - ordinal) for ordinal in same_day)
    return {0: 0, 1: 0, 2: 3}.get(distance, 6)