"""affordability/sanity check for a project before solving.

    python -m scripts.probe 1
"""

import asyncio
import sys
from collections import Counter

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.validate import validate


async def main(project_id: int) -> None:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        instance = await build_instance(session, project_id)
        problems = validate(instance)
        counter = Counter(p.code for p in problems)
        print("meetings:", len(instance.meetings))
        print("slots:", len(instance.slots), "rooms:", len(instance.rooms))
        print("allowed slot per meeting:", Counter(len(m.allowed_slots) for m in instance.meetings))
        print("population:", Counter(m.population for m in instance.meetings).most_common(8))
        print("weeks:", Counter(m.weeks for m in instance.meetings))
        print("room kinds:", Counter(m.room_kind for m in instance.meetings))
        print("rooms by kind:", Counter(r.kind for r in instance.rooms))
        print("capacity:", sorted(r.capacity for r in instance.rooms))
        print("problems:", counter)
        for p in problems:
            if p.severity == "blocking":
                print("  BLOCKING", p.code, p.message)
        # concurrency feasibility snapshot
        per_slot = Counter()
        for m in instance.meetings:
            for slot_id in m.allowed_slots:
                per_slot[slot_id] += 1
        print("max meetings per slot:", max(per_slot.values()))


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1))