"""زمان‌سنجی حل روی یک پروژهٔ واقعی.

    python -m scripts.bench_project 1 --per-level 30 --total 240
"""

import argparse
import asyncio
import time
from collections import Counter

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.metrics import compute_metrics
from app.solver.rooms import assign_rooms
from app.solver.solve import SolveConfig, solve_lexicographic


async def main(args) -> None:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        started = time.monotonic()
        instance = await build_instance(session, args.project)
        print(f"instance: {len(instance.meetings)} meetings in {time.monotonic()-started:.1f}s")

        marks = []

        def progress(info):
            marks.append((time.monotonic(), info))
            print(f"  [{info.get('stage')}] {info.get('level')}")

        config = SolveConfig(
            seconds_per_level=args.per_level,
            total_seconds=args.total,
            random_seed=args.seed,
        )
        result = solve_lexicographic(instance, config, progress)
        print(f"assigned {len(result.placements)} / {len(instance.meetings)}")
        for achievement in result.achievements:
            print(f"  {achievement.name:18s} {achievement.value} [{achievement.status}]")

        t0 = time.monotonic()
        rooms = assign_rooms(instance, result.placements)
        print(f"rooms: {len(rooms)} in {time.monotonic()-t0:.1f}s")

        metrics = compute_metrics(instance, result.placements)
        print("metrics:", metrics.as_dict())
        print("elapsed:", round(result.elapsed_seconds, 1))
        if result.unassigned:
            print("unassigned sample:", result.unassigned[:5])
        per_slot = Counter(result.placements.values())
        print("max per slot:", max(per_slot.values()), "slots used:", len(per_slot))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=int)
    parser.add_argument("--per-level", type=float, default=30.0)
    parser.add_argument("--total", type=float, default=240.0)
    parser.add_argument("--seed", type=int, default=42)
    asyncio.run(main(parser.parse_args()))