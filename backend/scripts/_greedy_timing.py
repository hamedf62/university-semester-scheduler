import asyncio
import time

from app.db import _session_factory
from app.services import instance_builder
from app.solver.goals import DEFAULT_ORDER, goal_value
from app.solver.heuristic import greedy_solution


async def main():
    async with _session_factory() as session:
        inst = await instance_builder.build_instance(session, 1)
    for seed in range(42, 48):
        t = time.perf_counter()
        sol = greedy_solution(inst, seed)
        dt = time.perf_counter() - t
        scores = {name: goal_value(inst, name, sol) for name in DEFAULT_ORDER}
        print(
            f"seed {seed} {len(sol)}/{len(inst.meetings)} {dt:.2f}s gap={scores.get('teacher_gap')} noon={scores.get('noon')} days={scores.get('teacher_days')}"
        )


if __name__ == "__main__":
    asyncio.run(main())
