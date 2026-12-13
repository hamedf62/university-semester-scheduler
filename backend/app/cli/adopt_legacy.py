"""Offline, one-time adoption of the known pre-room-kind create_all schema."""
import asyncio
import os
from pathlib import Path
from typing import NoReturn

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Enum, inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.services.legacy_metadata import metadata

LEGACY_REVISION = 'e71b3c5d90af'


def refuse(reason: str) -> NoReturn:
    raise RuntimeError(f'adoption refused: {reason}')


def verify(conn):
    schema = inspect(conn)
    tables = set(schema.get_table_names())
    expected = set(metadata.tables)
    if tables != expected:
        refuse(f'missing tables {sorted(expected - tables)}; unexpected tables {sorted(tables - expected)}')
    if schema.get_view_names():
        refuse('unexpected views')
    if conn.dialect.name == 'sqlite':
        custom = conn.scalar(text("SELECT name FROM sqlite_master WHERE type='trigger' LIMIT 1"))
        if conn.exec_driver_sql('PRAGMA foreign_key_check').first():
            refuse('existing foreign key violation')
    else:
        custom = conn.scalar(text("SELECT tgname FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
                                  "WHERE NOT t.tgisinternal AND c.relnamespace=current_schema()::regnamespace LIMIT 1"))
    if custom:
        refuse(f'unexpected trigger {custom}')

    # Autogenerate compares columns, nullability, defaults, indexes, FKs and uniques,
    # but not primary keys, CHECKs or native enum labels. Check these separately.
    ctx = MigrationContext.configure(conn, opts={'compare_type': True, 'compare_server_default': True})
    differences = compare_metadata(ctx, metadata)
    if differences:
        refuse(f'schema differs from the historical release: {differences[0]}')
    for table in metadata.sorted_tables:
        if schema.get_pk_constraint(table.name)['constrained_columns'] != list(table.primary_key.columns.keys()):
            refuse(f'{table.name}: primary key mismatch')
        if schema.get_check_constraints(table.name):
            refuse(f'{table.name}: unexpected CHECK')
        for col in schema.get_columns(table.name):
            expected_type = table.c[col['name']].type
            declared = expected_type.compile(dialect=conn.dialect)
            if conn.dialect.name == 'postgresql' and declared == 'FLOAT':
                declared = 'DOUBLE PRECISION'  # PostgreSQL normalizes unqualified FLOAT.
            if declared != col['type'].compile(dialect=conn.dialect):
                refuse(f"{table.name}.{col['name']}: type mismatch")
            if (conn.dialect.name == 'postgresql' and isinstance(expected_type, Enum)
                    and col['type'].enums != expected_type.enums):
                refuse(f"{table.name}.{col['name']}: enum mismatch")


def upgrade(conn):
    if conn.dialect.name not in {'sqlite', 'postgresql'}:
        refuse('unsupported database')
    if conn.dialect.name == 'sqlite':
        # sqlite3 legacy transaction mode does not BEGIN for DDL. Keep even a
        # failed batch table rebuild and the version-table creation reversible.
        conn.exec_driver_sql('BEGIN IMMEDIATE')
    verify(conn)
    config = Config(str(Path(__file__).resolve().parents[2] / 'alembic.ini'))
    config.attributes['connection'] = conn
    command.stamp(config, LEGACY_REVISION)
    command.upgrade(config, 'head')
    if conn.dialect.name == 'sqlite' and conn.exec_driver_sql('PRAGMA foreign_key_check').first():
        refuse('upgrade produced a foreign key violation')


async def main():
    url = os.environ.get('DATABASE_URL')
    if not url:
        refuse('set DATABASE_URL explicitly')
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(upgrade)
    finally:
        await engine.dispose()


if __name__ == '__main__':
    asyncio.run(main())
