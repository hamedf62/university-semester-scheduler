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
    print("placements", len(pl))
    for var, value in _greedy_hint(inst, bundle, pl).items():
        bundle.model.add_hint(var, value)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 60
    solver.parameters.fix_variables_to_their_hinted_value = True
    solver.parameters.num_workers = 1
    st = solver.solve(bundle.model)
    print("hint fix status:", solver.status_name(st), solver.wall_time)
    print("hint check:", solver.solution_info())


if __name__ == "__main__":
    asyncio.run(main())
