import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./scheduler.db")

engine = create_async_engine(DATABASE_URL, echo=False, future=True)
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
