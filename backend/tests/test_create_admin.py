"""نخستین حساب مدیر: پیش‌شرط ورود به یک نصب تازه.

نصب تازه هیچ کاربری ندارد و `POST /auth/users` خودش نیازمند ورود مدیر است؛
بدون این فرمان، پشته بالا می‌آید ولی هیچ‌کس نمی‌تواند وارد شود.
"""

import sqlite3

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import db as db_module
from app.cli import create_admin as cli
from app.models.auth import Role
from app.services.auth import verify_password


def _run(tmp_path, monkeypatch, *, username="root", password="Secret#12345"):
    """فرمان را روی یک SQLite موقت اجرا می‌کند، نه پایگاه‌دادهٔ واقعی."""
    url = f"sqlite+aiosqlite:///{tmp_path}/boot.db"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("ADMIN_USERNAME", username)
    monkeypatch.setenv("ADMIN_PASSWORD", password)

    # ماژول db آدرس را در زمان import خوانده است؛ برای همین اجرا موتور را
    # به فایل موقت وصل می‌کنیم تا پایگاه‌دادهٔ واقعی لمس نشود.
    engine = create_async_engine(url)
    monkeypatch.setattr(db_module, "engine", engine)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db_module, "_session_factory", factory)
    monkeypatch.setattr(cli, "_session_factory", factory)
    return cli.main([])


def _users(path):
    with sqlite3.connect(path) as con:
        return con.execute(
            "select username, role, must_change_password from app_user"
        ).fetchall()


def test_first_admin_is_created_and_flagged_for_password_change(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch) == 0

    rows = _users(tmp_path / "boot.db")
    assert len(rows) == 1
    username, role, must_change = rows[0]
    assert username == "root"
    # SQLAlchemy نام Enum را ذخیره می‌کند (هم SQLite و هم Postgres).
    assert role == Role.SCHEDULER.name
    assert must_change == 1


def test_created_password_actually_verifies(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch, password="Secret#12345") == 0

    with sqlite3.connect(tmp_path / "boot.db") as con:
        stored = con.execute("select password_hash from app_user").fetchone()[0]

    assert verify_password("Secret#12345", stored)
    assert not verify_password("wrong-password", stored)


def test_existing_username_is_never_overwritten(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch) == 0
    with sqlite3.connect(tmp_path / "boot.db") as con:
        before = con.execute("select password_hash from app_user").fetchone()[0]

    # اجرای دوباره باید رد شود تا رمز موجود پاک یا جایگزین نشود.
    assert _run(tmp_path, monkeypatch, password="Another#12345") == 1

    with sqlite3.connect(tmp_path / "boot.db") as con:
        after = con.execute("select password_hash from app_user").fetchone()[0]
    assert after == before


def test_short_password_is_refused(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch, password="short") == 2
    # پیش از هر نوشتن رد می‌شود؛ حتی فایل پایگاه‌داده ساخته نمی‌شود.
    assert not (tmp_path / "boot.db").exists()


def test_missing_password_explains_usage(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/boot.db")
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert cli.main([]) == 2
    assert "ADMIN_PASSWORD" in capsys.readouterr().err
