import asyncio

from ortools.sat.python import cp_model
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.heuristic import greedy_solution
from app.solver.model import build_model
from app.solver.solve import _greedy_hint


async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        inst = await build_instance(s, 1)
    bundle = build_model(inst)
    pl = greedy_solution(inst)
    for var, value in _greedy_hint(inst, bundle, pl).items():
        bundle.model.add_hint(var, value)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 40
    solver.parameters.num_workers = 6
    solver.parameters.log_search_progress = True
    st = solver.solve(bundle.model)
    print("STATUS", solver.status_name(st), solver.wall_time)
    print(solver.response_stats()[:2000])


if __name__ == "__main__":
    asyncio.run(main())
