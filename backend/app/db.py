import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./scheduler.db")

_engine_kwargs: dict = {"echo": False, "future": True}
if not DATABASE_URL.startswith("sqlite"):
    _engine_kwargs.update({"pool_pre_ping": True, "pool_recycle": 1800})

engine = create_async_engine(DATABASE_URL, **_engine_kwargs)
_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    from app.services.migrations import require_room_schema
    from app.services.room_kinds import seed_room_kinds

    async with engine.begin() as conn:
        await conn.run_sync(require_room_schema)
        await conn.run_sync(SQLModel.metadata.create_all)
        await seed_room_kinds(conn)


async def get_session():
    async with _session_factory() as session:
        yield session
