import asyncio

from ortools.sat.python import cp_model
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.goals import add_goal
from app.solver.heuristic import greedy_solution
from app.solver.model import build_model
from app.solver.solve import _greedy_hint


async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        inst = await build_instance(s, 1)
    bundle = build_model(inst)
    hint = _greedy_hint(inst, bundle, greedy_solution(inst, seed=42))
    print("hint size", len(hint))
    expr = add_goal(inst, bundle, "unassigned")
    bundle.model.minimize(expr)
    bundle.model.clear_hints()
    for v, val in hint.items():
        bundle.model.add_hint(v, val)
    for workers in (1, 6):
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 30
        solver.parameters.num_workers = workers
        solver.parameters.random_seed = 42
        st = solver.solve(bundle.model)
        print(
            "workers",
            workers,
            "->",
            solver.status_name(st),
            round(solver.wall_time, 1),
            "obj",
            solver.objective_value if st in (cp_model.FEASIBLE, cp_model.OPTIMAL) else None,
        )


if __name__ == "__main__":
    asyncio.run(main())
