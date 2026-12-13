"""Upgrade real legacy data, including the pre-Alembic/create_all deployment shape."""
import asyncio
import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.fixture(params=["sqlite", "postgresql"])
async def migration_db(request, tmp_path, monkeypatch):
    admin = None
    if request.param == "postgresql":
        base = os.getenv("TEST_POSTGRES_URL")
        if not base:
            pytest.skip("requires disposable PostgreSQL via TEST_POSTGRES_URL")
        name = "test_room_" + uuid.uuid4().hex
        base = make_url(base).set(drivername="postgresql+asyncpg")
        admin = create_async_engine(base, isolation_level="AUTOCOMMIT")
        async with admin.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
        url = base.set(database=name).render_as_string(hide_password=False)
    else:
        url = f"sqlite+aiosqlite:///{tmp_path}/upgrade.db"
    monkeypatch.setenv("DATABASE_URL", url)
    engine = create_async_engine(url)
    try:
        yield engine
    finally:
        await engine.dispose()
        if admin:
            async with admin.connect() as conn:
                await conn.execute(text(f'DROP DATABASE "{name}"'))
            await admin.dispose()


async def migrate(action, revision):
    await asyncio.to_thread(action, Config("alembic.ini"), revision)


async def test_startup_requires_migration(migration_db, monkeypatch):
    from app import db
    monkeypatch.setattr(db, 'engine', migration_db)
    await migrate(command.upgrade, 'e71b3c5d90af')
    with pytest.raises(RuntimeError, match='alembic upgrade head'):
        await db.init_db()
    async with migration_db.connect() as conn:
        assert not await conn.run_sync(lambda c: inspect(c).has_table('room_kind'))


async def test_fresh_startup(migration_db, monkeypatch):
    from app import db
    monkeypatch.setattr(db, 'engine', migration_db)
    await db.init_db()
    await db.init_db()
    async with migration_db.connect() as conn:
        assert await conn.scalar(text('SELECT count(*) FROM room_kind')) == 9


async def test_empty_migrated_database_supports_app_roles(migration_db, monkeypatch):
    from app import db
    from app.models.auth import Role, User
    from app.services.migrations import ensure_schema
    from sqlalchemy.ext.asyncio import AsyncSession

    await migrate(command.upgrade, 'head')
    monkeypatch.setattr(db, 'engine', migration_db)
    await db.init_db()
    await ensure_schema(migration_db)
    async with AsyncSession(migration_db) as session:
        for role in Role:
            session.add(User(role=role, username=role.value, display_name=role.value, password_hash='unused'))
        await session.commit()


async def test_upgrade_legacy_rows(migration_db):
    engine = migration_db
    await migrate(command.upgrade, "e71b3c5d90af")
    async with engine.begin() as conn:
        for sql in [
            "INSERT INTO term VALUES (1,'old',1400,'FIRST','2020-01-01','2020-12-01',16,true,CURRENT_TIMESTAMP)",
            "INSERT INTO project VALUES (4,'P',1,'',true,CURRENT_TIMESTAMP)",
            "INSERT INTO classroom VALUES (12,'R','R','',NULL,32,'COMPUTER_SITE',true)",
            "INSERT INTO course VALUES (3,'C','C',2,0,'NORMAL',1,80,NULL,'')",
            "INSERT INTO section VALUES (7,4,3,NULL,'01',20,NULL,NULL,'BOTH','')",
        ]:
            await conn.execute(text(sql))
        if engine.dialect.name == "sqlite":
            await conn.execute(text("UPDATE course SET required_room_type='normal'"))
        # Runtime create_all supplied this table on pre-Alembic deployments.
        await conn.execute(text('CREATE TABLE term_course (project_id INTEGER REFERENCES project(id), '
                                'course_id INTEGER REFERENCES course(id), selected_by INTEGER REFERENCES app_user(id), '
                                'updated_at TIMESTAMP NOT NULL, PRIMARY KEY(project_id,course_id))'))
        await conn.execute(text('INSERT INTO term_course VALUES (4,3,NULL,CURRENT_TIMESTAMP)'))
    await migrate(command.upgrade, "head")
    async with engine.begin() as conn:
        for table, col, expected in [("classroom", "type", (12, "computer_site")),
                                      ("course", "required_room_type", (3, "normal")),
                                      ("section", "required_room_type", (7, None))]:
            assert (await conn.execute(text(f"SELECT id,{col} FROM {table}"))).one() == expected
            keys = await conn.run_sync(lambda c: inspect(c).get_foreign_keys(table))
            assert any(k["referred_table"] == "room_kind" and k["constrained_columns"] == [col] for k in keys)
        assert await conn.scalar(text("SELECT policy_json FROM project WHERE id=4")) == "{}"
        assert (await conn.execute(text('SELECT project_id,course_id,required_room_type FROM term_course'))).one() == (4,3,None)
        await conn.execute(text("UPDATE term_course SET required_room_type='gym'"))
        await conn.execute(text("UPDATE classroom SET type='gym'"))
        assert await conn.scalar(text("SELECT count(*) FROM room_kind")) == 9
        assert "ix_classroom_code" in await conn.run_sync(lambda c: [i["name"] for i in inspect(c).get_indexes("classroom")])
    await migrate(command.downgrade, "f12a810bc901")
    with pytest.raises(RuntimeError, match="classroom"):
        await migrate(command.downgrade, "e71b3c5d90af")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE classroom SET type='computer_site'"))
        await conn.execute(text("INSERT INTO room_kind VALUES ('custom','Custom',true)"))
    with pytest.raises(RuntimeError, match="custom"):
        await migrate(command.downgrade, "e71b3c5d90af")
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM room_kind WHERE code='custom'"))
    await migrate(command.downgrade, "e71b3c5d90af")
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT type FROM classroom WHERE id=12")) == "COMPUTER_SITE"

async def adopt():
    import sys
    proc = await asyncio.create_subprocess_exec(
        sys.executable, '-m', 'app.cli.adopt_legacy',
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    output, _ = await proc.communicate()
    return proc.returncode, output.decode()


async def test_adopt_unstamped_create_all(migration_db, monkeypatch):
    from app import db
    from app.services.legacy_metadata import metadata

    monkeypatch.setattr(db, 'engine', migration_db)
    async with migration_db.begin() as conn:
        await conn.run_sync(metadata.create_all)
        await conn.execute(text("INSERT INTO classroom VALUES (12,'R','R','',NULL,32,'LAB',true)"))
    with pytest.raises(RuntimeError, match='python -m app.cli.adopt_legacy'):
        await db.init_db()
    status, msg = await adopt()
    assert status == 0, msg
    async with migration_db.connect() as conn:
        assert await conn.scalar(text('SELECT version_num FROM alembic_version')) == 'f12a810bc903'
        assert (await conn.execute(text('SELECT id,type FROM classroom'))).one() == (12, 'lab')
        assert await conn.scalar(text('SELECT count(*) FROM room_kind')) == 9
    assert (await adopt())[0] != 0  # never re-stamp an existing migration history


@pytest.mark.parametrize('drift', [
    'DROP TABLE term_course',
    'DROP INDEX ix_teacher_national_code',
    'ALTER TABLE project ADD COLUMN policy_json VARCHAR',
    'CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)',
])
async def test_adoption_refuses_drift_without_writes(migration_db, drift):
    from app.services.legacy_metadata import metadata

    async with migration_db.begin() as conn:
        await conn.run_sync(metadata.create_all)
        await conn.execute(text(drift))
        await conn.execute(text("INSERT INTO classroom VALUES (12,'R','R','',NULL,32,'LAB',true)"))
    status, msg = await adopt()
    assert status != 0 and 'adoption refused' in msg, msg
    async with migration_db.connect() as conn:
        tables = await conn.run_sync(lambda c: inspect(c).get_table_names())
        assert 'room_kind' not in tables
        if 'alembic_version' in tables:
            assert drift.startswith('CREATE TABLE alembic_version')
            assert await conn.scalar(text('SELECT count(*) FROM alembic_version')) == 0
        assert await conn.scalar(text('SELECT type FROM classroom WHERE id=12')) == 'LAB'

async def test_failed_adoption_rolls_back_stamp_and_ddl(migration_db):
    from app.services.legacy_metadata import metadata

    async with migration_db.begin() as conn:
        await conn.run_sync(metadata.create_all)
        if migration_db.dialect.name == 'postgresql':
            # A valid enum can't store bad labels. Break the *upgrade* after the
            # stamp via a relation-name collision (not an application table).
            await conn.execute(text('CREATE SEQUENCE room_kind'))
        else:
            await conn.execute(text("INSERT INTO classroom VALUES (12,'R','R','',NULL,32,'UNKNOWN',true)"))
    status, msg = await adopt()
    assert status != 0 and 'Running upgrade e71b3c5d90af' in msg, msg
    async with migration_db.connect() as conn:
        tables = await conn.run_sync(lambda c: inspect(c).get_table_names())
        assert set(tables) == set(metadata.tables)
