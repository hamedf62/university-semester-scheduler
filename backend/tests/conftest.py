import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.db import get_session
from app.main import app
from app.models.auth import Role, User
from app.services.auth import hash_password
from app.services.room_kinds import seed_room_kinds


@pytest.fixture
async def session(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)
        await seed_room_kinds(connection)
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


async def login_as(client: TestClient, session, username: str, role: Role) -> TestClient:
    """کاربر با نقش داده‌شده می‌سازد و وارد می‌کند."""
    password = "pass1234"
    session.add(
        User(
            username=username,
            password_hash=hash_password(password),
            display_name=username,
            role=role,
        )
    )
    await session.commit()
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
async def scheduler_client(client, session):
    return await login_as(client, session, "scheduler", Role.SCHEDULER)


@pytest.fixture
async def expert_client(client, session):
    return await login_as(client, session, "expert", Role.DEPARTMENT_EXPERT)


@pytest.fixture
async def education_client(client, session):
    return await login_as(client, session, "education", Role.EDUCATION_ADMIN)