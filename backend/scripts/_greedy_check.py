import asyncio
from collections import Counter, defaultdict

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.heuristic import greedy_solution
from app.solver.rooms import _bipartite


async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        inst = await build_instance(s, 1)
    pl = greedy_solution(inst)
    print("greedy placed", len(pl), "/", len(inst.meetings))
    by_key = {m.key: m for m in inst.meetings}
    slots = {s.id: s for s in inst.slots}
    errs = Counter()
    teacher = defaultdict(list)
    group_slot_week = Counter()
    teacher_load = Counter()
    secday = Counter()
    per_slot = defaultdict(list)
    for key, slot_id in pl.items():
        m = by_key[key]
        if slot_id not in m.allowed_slots:
            errs["not_allowed"] += 1
        if m.teacher_id is not None:
            teacher[(m.teacher_id, slot_id)].append(m)
            teacher_load[m.teacher_id] += 1
        secday[(m.section_id, slots[slot_id].day)] += 1
        for w in m.weeks:
            per_slot[(slot_id, w, m.room_kind)].append(m)
            for group_id in m.group_ids:
                group_slot_week[group_id, slot_id, w] += 1
    for count in group_slot_week.values():
        if count > 1:
            errs["student_group_clash"] += count - 1
    for teacher_id, limit in inst.teacher_max_sessions.items():
        if teacher_load[teacher_id] > limit:
            errs["teacher_load_limit"] += teacher_load[teacher_id] - limit
    for ms in teacher.values():
        for i in range(len(ms)):
            for j in range(i + 1, len(ms)):
                if set(ms[i].weeks) & set(ms[j].weeks):
                    errs["teacher_clash"] += 1
    for n in secday.values():
        limit = inst.max_sessions_per_day_per_section
        if n > limit:
            errs["section_day_limit"] += n - limit
    rooms_by_kind = defaultdict(list)
    for room in inst.rooms:
        rooms_by_kind[room.kind].append(room)
    for (slot_id, _week, _kind), ms in per_slot.items():
        try:
            _bipartite(ms, rooms_by_kind, slot_id, set())
        except RuntimeError:
            errs["room_mismatch_buckets"] += 1
    print("violations:", dict(errs))
    used = Counter(slots[i].ordinal for i in pl.values())
    print("by ordinal:", sorted(used.items()))
    print("by day:", sorted(Counter(slots[i].day for i in pl.values()).items()))


if __name__ == "__main__":
    asyncio.run(main())
