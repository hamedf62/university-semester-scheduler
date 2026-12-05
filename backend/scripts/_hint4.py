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
    pl = greedy_solution(inst)

    # B: hard bound 0 + objective + hint
    bundle = build_model(inst)
    obj = sum(bundle.unassigned.values())
    bundle.model.add(obj <= 0)
    bundle.model.minimize(obj)
    for var, value in _greedy_hint(inst, bundle, pl).items():
        bundle.model.add_hint(var, value)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 60
    solver.parameters.num_workers = 6
    st = solver.solve(bundle.model)
    objective = solver.objective_value if st in (cp_model.FEASIBLE, cp_model.OPTIMAL) else None
    print("B with bound:", solver.status_name(st), round(solver.wall_time, 1), objective)


if __name__ == "__main__":
    asyncio.run(main())
