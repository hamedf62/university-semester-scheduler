"""آزمون مقیاس: یک دانشگاه کامل با هزاران جلسه.

Dataset را در حافظه می‌سازد (بدون DB) تا تنها هزینه، حل باشد.
اجرا: .venv/bin/python scripts/scale_bench.py <programs> <courses> <groups_per> <seconds>
"""

import random
import sys
import time

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.rooms import assign_rooms
from app.solver.solve import SolveConfig, solve_lexicographic

SLOT_TIMES = 6
DAYS = 6
DEGREES = ("bachelor", "master")


def build(programs: int, courses_per: int, groups_per: int, rooms_per: int, seed: int = 5):
    rng = random.Random(seed)
    slots = tuple(
        Slot(id=day * SLOT_TIMES + ordinal + 1, day=day, ordinal=ordinal, weight=4)
        for day in range(DAYS)
        for ordinal in range(SLOT_TIMES)
    )
    rooms = tuple(
        Room(id=i + 1, code=f"R{i + 1}", kind="normal", capacity=rng.choice([30, 40, 50, 60]))
        for i in range(rooms_per)
    )

    meetings = []
    group_ids = []
    for program in range(programs):
        degree = DEGREES[program % 2]
        for group_index in range(groups_per):
            population = rng.randint(20, 45)
            gid = len(group_ids) + 1
            group_ids.append((gid, population))
            for course in range(courses_per):
                units = rng.choice([1, 2, 2, 3, 3, 4])
                n_both, n_alt = units // 2, units % 2
                pattern = [(0, 1)] * n_both + [(0,)] * n_alt
                if not pattern:
                    pattern = [(0, 1)]
                teacher = 1000 + program * 40 + course
                allowed = tuple(s.id for s in slots)
                for index, weeks in enumerate(pattern):
                    meetings.append(
                        Meeting(
                            key=f"{gid}-{course}-{index}",
                            section_id=gid * 100 + course,
                            meeting_index=index,
                            course_id=program * 100 + course,
                            course_name=f"درس {program}-{course}",
                            section_code=f"{group_index + 1:02d}",
                            teacher_id=teacher,
                            teacher_name=f"استاد {teacher}",
                            room_kind="normal",
                            population=population,
                            group_ids=(gid,),
                            group_names=(f"گروه {gid}",),
                            allowed_slots=allowed,
                            weeks=weeks,
                            degree=degree,
                        )
                    )

    instance = Instance(
        meetings=tuple(meetings),
        slots=slots,
        rooms=rooms,
        group_population=dict(group_ids),
    )
    return instance


def main() -> int:
    programs = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    courses = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    groups = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    seconds = float(sys.argv[4]) if len(sys.argv) > 4 else 6.0

    instance = build(programs, courses, groups, rooms_per=max(20, programs * 2))
    print(
        f"{len(instance.meetings)} جلسه، {len(instance.slots)} بازه، "
        f"{len(instance.rooms)} کلاس، {len(instance.group_population)} گروه"
    )
    started = time.time()
    result = solve_lexicographic(
        instance,
        SolveConfig(seconds_per_level=seconds, total_seconds=seconds * 7),
    )
    elapsed = time.time() - started
    print(
        f"assigned={result.assigned_count}/{len(instance.meetings)} "
        f"unassigned={result.bindings.get('unassigned')} "
        f"teacher_gap={result.bindings.get('teacher_gap')} "
        f"noon={result.bindings.get('noon')} "
        f"in {elapsed:.0f}s"
    )
    try:
        assign_rooms(instance, result.placements)
        print("rooms: ok")
    except RuntimeError as exc:
        print("rooms: FAILED", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())