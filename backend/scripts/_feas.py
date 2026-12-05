import asyncio
import time

from ortools.sat.python import cp_model
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.model import build_model


async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        inst = await build_instance(s, 1)
    t0 = time.monotonic()
    bundle = build_model(inst)
    print("model built in", round(time.monotonic() - t0, 2), "s")
    proto = bundle.model.proto
    print("vars", len(proto.variables), "constraints", len(proto.constraints))
    bundle.model.add(sum(bundle.unassigned.values()) == 0)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 60
    solver.parameters.num_workers = 6
    st = solver.solve(bundle.model)
    print("status", solver.status_name(st), solver.wall_time)


if __name__ == "__main__":
    asyncio.run(main())
