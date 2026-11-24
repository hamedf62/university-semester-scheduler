"""آزمون پایداری: حل مکرر با seedهای مختلف و بازبینی محدودیت‌های سخت.

اجرا: .venv/bin/python scripts/robustness.py [runs] [seconds]
هر اجرا از دیتابیس فعلی instance می‌سازد و خروجی را مستقلاً بازبینی می‌کند.
"""

import asyncio
import sys
import time
from collections import Counter, defaultdict

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.metrics import compute_metrics
from app.solver.rooms import assign_rooms
from app.solver.solve import SolveConfig, solve_lexicographic
from app.solver.validate import blocking_count, validate


def check(instance, placements, rooms_assigned) -> list[str]:
    """بازبینی مستقل: هیچ‌کدام از این‌ها نباید نقض شود."""
    errors: list[str] = []
    slots = {s.id: s for s in instance.slots}
    meetings = {m.key: m for m in instance.meetings}
    room_by_id = {r.id: r for r in instance.rooms}
    room_of = {a.meeting_key: a.room_id for a in rooms_assigned}

    # ۱) کلیدهای ناشناخته
    for key in placements:
        if key not in meetings:
            errors.append(f"جلسهٔ ناشناخته: {key}")

    # ۲) تعارض کلاس فیزیکی با احتساب هفته
    occupied = defaultdict(int)
    for key, slot_id in placements.items():
        room_id = room_of.get(key)
        if room_id is None:
            errors.append(f"بدون کلاس: {key}")
            continue
        for week in meetings[key].weeks:
            occupied[(room_id, slot_id, week)] += 1
    for cell, count in occupied.items():
        if count > 1:
            errors.append(f"تعارض کلاس {cell} × {count}")

    # ۳) تعارض استاد
    teacher_busy = defaultdict(int)
    for key, slot_id in placements.items():
        meeting = meetings[key]
        if meeting.teacher_id is None:
            continue
        for week in meeting.weeks:
            teacher_busy[(meeting.teacher_id, slot_id, week)] += 1
    for cell, count in teacher_busy.items():
        if count > 1:
            errors.append(f"تعارض استاد {cell} × {count}")

    # ۴) تعارض گروه دانشجویی
    group_busy = defaultdict(int)
    for key, slot_id in placements.items():
        for gid in meetings[key].group_ids:
            for week in meetings[key].weeks:
                group_busy[(gid, slot_id, week)] += 1
    for cell, count in group_busy.items():
        if count > 1:
            errors.append(f"تعارض گروه {cell} × {count}")

    # ۵) ظرفیت و نوع کلاس
    for key, slot_id in placements.items():
        meeting = meetings[key]
        room = room_by_id.get(room_of.get(key))
        if room is None:
            continue
        if room.capacity < meeting.population:
            errors.append(f"کمبود ظرفیت {key}: {meeting.population}>{room.capacity}")
        if room.kind != meeting.room_kind:
            errors.append(f"نوع نامناسب {key}: {room.kind}!={meeting.room_kind}")

    # ۶) بازهٔ مجاز جلسه (پنجرهٔ استاد و روزهای مجاز گروه)
    for key, slot_id in placements.items():
        meeting = meetings[key]
        if meeting.allowed_slots and slot_id not in meeting.allowed_slots:
            errors.append(f"خارج از بازهٔ مجاز {key}: slot {slot_id}")

    # ۷) کلاس در دسترس نباشد
    for key, slot_id in placements.items():
        room = room_by_id.get(room_of.get(key))
        if room and slot_id in room.unavailable_slots:
            errors.append(f"کلاس در دسترس نیست {key}: slot {slot_id}")

    return errors


async def main(runs: int, seconds: float) -> int:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        instance = await build_instance(session, 1)

    problems = validate(instance)
    blocking = blocking_count(problems)
    print(f"instance: {len(instance.meetings)} جلسه، {len(instance.slots)} بازه، "
          f"{len(instance.rooms)} کلاس | blocking={blocking}")
    if blocking:
        for p in [x for x in problems if x.severity == "blocking"][:5]:
            print("  -", p.code, p.message[:80])
        return 1

    failures = 0
    for index in range(runs):
        seed = 1000 + index * 7
        started = time.time()
        result = solve_lexicographic(
            instance,
            SolveConfig(
                seconds_per_level=seconds,
                total_seconds=seconds * 7,
                random_seed=seed,
            ),
        )
        rooms = assign_rooms(instance, result.placements)
        elapsed = time.time() - started
        errors = check(instance, result.placements, rooms)
        metrics = compute_metrics(instance, result.placements)

        status = "OK " if not errors else "FAIL"
        print(
            f"[{index + 1}/{runs}] seed={seed} {status} "
            f"assigned={result.assigned_count}/{len(instance.meetings)} "
            f"unassigned={result.bindings.get('unassigned')} "
            f"teacher_gap={result.bindings.get('teacher_gap')} "
            f"noon={result.bindings.get('noon')} "
            f"days={metrics.student_presence_days} "
            f"({elapsed:.0f}s)"
        )
        for error in errors[:6]:
            print("     !", error)
        if errors:
            failures += 1

    print()
    if failures:
        print(f"❌ {failures} از {runs} اجرا نامعتبر بود")
        return 1
    print(f"✅ همهٔ {runs} اجرا از نظر محدودیت‌های سخت معتبر بودند")
    return 0


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    per_level = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
    sys.exit(asyncio.run(main(count, per_level)))