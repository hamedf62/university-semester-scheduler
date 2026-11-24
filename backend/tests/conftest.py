import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.db import get_session
from app.main import app


@pytest.fixture
async def session(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


@pytest.fixture
def client(session):
    async def override():
        yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
async def scheduler_client(client, session):
    """کاربر scheduler می‌سازد و لاگین می‌کند."""
    from app.models.auth import Role, User
    from app.services.auth import hash_password

    session.add(
        User(
            username="scheduler",
            password_hash=hash_password("pass1234"),
            display_name="مسئول برنامه‌ریزی",
            role=Role.SCHEDULER,
        )
    )
    await session.commit()
    response = client.post(
        "/api/auth/login", json={"username": "scheduler", "password": "pass1234"}
    )
    assert response.status_code == 200, response.text
    return client
