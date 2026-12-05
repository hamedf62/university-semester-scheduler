import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.heuristic import greedy_solution
from app.solver.metrics import compute_metrics


async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        inst = await build_instance(s, 1)
    pl = greedy_solution(inst)
    m = compute_metrics(inst, pl)
    print("GREEDY (without room assignments):", m.as_dict())


if __name__ == "__main__":
    asyncio.run(main())
