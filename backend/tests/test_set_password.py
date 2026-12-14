"""بازنشانی رمز کاربر موجود از داخل ایمیج (مسیر بازیابی مدیر)."""

import asyncio
import sqlite3

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import db as db_module
from app.cli import set_password as cli
from app.services.auth import hash_password, verify_password


@pytest.fixture
def database(tmp_path, monkeypatch):
    """پایگاه‌دادهٔ موقت SQLite و مسیر فایلش؛ هیچ پایگاه‌دادهٔ واقعی لمس نمی‌شود."""
    path = tmp_path / "reset.db"
    url = f"sqlite+aiosqlite:///{path}"
    async_engine = create_async_engine(url)
    factory = async_sessionmaker(async_engine, expire_on_commit=False)
    monkeypatch.setattr(db_module, "engine", async_engine)
    monkeypatch.setattr(db_module, "_session_factory", factory)
    monkeypatch.setattr(cli, "_session_factory", factory)
    return path


def _seed(username="admin", password="Old#12345"):
    async def seed():
        # init_db جدول‌ها را می‌سازد؛ همان مسیری که فرمان در ایمیج طی می‌کند.
        await db_module.init_db()
        async with db_module._session_factory() as session:
            from app.models.auth import Role, User

            session.add(
                User(
                    username=username,
                    password_hash=hash_password(password),
                    display_name="مدیر",
                    role=Role.SCHEDULER,
                )
            )
            await session.commit()

    asyncio.run(seed())


def _stored(path, username="admin"):
    with sqlite3.connect(path) as con:
        return con.execute(
            "select password_hash, must_change_password from app_user where username = ?",
            (username,),
        ).fetchone()


def test_reset_replaces_password_and_forces_change(database, monkeypatch):
    _seed()
    monkeypatch.setenv("PASSWORD", "New#12345")

    assert cli.main(["--username", "admin"]) == 0

    stored, must_change = _stored(database)
    assert verify_password("New#12345", stored)
    assert not verify_password("Old#12345", stored)
    assert must_change == 1


def test_unknown_user_is_refused(database, monkeypatch):
    _seed()
    monkeypatch.setenv("PASSWORD", "New#12345")

    assert cli.main(["--username", "ghost"]) == 1


def test_short_password_never_writes(database, monkeypatch):
    _seed()
    before = _stored(database)
    monkeypatch.setenv("PASSWORD", "short")

    assert cli.main(["--username", "admin"]) == 2
    assert _stored(database) == before


def test_missing_password_explains_usage(database, monkeypatch, capsys):
    monkeypatch.delenv("PASSWORD", raising=False)
    assert cli.main(["--username", "admin"]) == 2
    assert "PASSWORD" in capsys.readouterr().err
