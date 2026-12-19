"""به‌روزرسانی اسکیمای پایگاه‌دادهٔ در حال اجرا (SQLite/Postgres).

استقرار این سامانه با `init_db()` (create_all) بالا می‌آید، نه با alembic؛
پس تغییر ستون‌های موجود باید در زمان اجرا هم اعمال شود. این ماژول فقط
کارهایی را می‌کند که `create_all` نمی‌تواند: افزودن ستون به جدول موجود و
nullable کردن `teacher.code` در SQLite (که ALTER TABLE پشتیبانی نمی‌کند و
بازسازی جدول لازم دارد). ایدمپوتنت است و در هر شروع سرور اجرا می‌شود.
"""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.services.teacher_identity import split_full_name

_TEACHER_DDL_SQLITE = """
CREATE TABLE teacher__new (
    id INTEGER NOT NULL,
    first_name VARCHAR NOT NULL DEFAULT '',
    last_name VARCHAR NOT NULL DEFAULT '',
    name VARCHAR NOT NULL DEFAULT '',
    code VARCHAR,
    national_code VARCHAR,
    department VARCHAR NOT NULL DEFAULT '',
    faculty_id INTEGER,
    rank VARCHAR,
    employment VARCHAR,
    email VARCHAR,
    mobile VARCHAR,
    max_sessions_per_week INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(faculty_id) REFERENCES faculty (id)
)
"""


def require_room_schema(connection) -> None:
    """Refuse legacy/partially migrated databases before create_all adds anything."""
    schema = inspect(connection)
    tables = set(schema.get_table_names())
    guidance = (
        'back up and run alembic upgrade head' if 'alembic_version' in tables
        and connection.scalar(text('SELECT count(*) FROM alembic_version'))
        else 'back up and run python -m app.cli.adopt_legacy on an offline copy; see deploy/README.md'
    )
    for table, column in [('classroom', 'type'), ('course', 'required_room_type'),
                          ('section', 'required_room_type'), ('term_course', 'required_room_type')]:
        if table in tables and not any(
            fk['constrained_columns'] == [column] and fk['referred_table'] == 'room_kind'
            and fk['referred_columns'] == ['code'] for fk in schema.get_foreign_keys(table)
        ):
            raise RuntimeError(f'{table}.{column}: migration required; {guidance}')
    if 'project' in tables and 'policy_json' not in _columns(connection, 'project'):
        raise RuntimeError(f'project.policy_json: migration required; {guidance}')


async def ensure_schema(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        await conn.run_sync(require_room_schema)
        dialect = conn.dialect.name
        if dialect == "sqlite":
            await _sqlite(conn)
            await _sqlite_term_scoped(conn)
        elif dialect == "postgresql":
            await _postgres(conn)
        await _user_teacher_link(conn)
        await _user_must_change_password(conn)
        await _course_catalog_columns(conn)
        await _section_group_partition_columns(conn)
        await _studentgroup_program_code_index(conn)
        await conn.commit()


async def _studentgroup_program_code_index(conn) -> None:
    """کد گروه ورودی (`4021`, `4031`, ...) به‌صورت ترکیبی در هر رشته یکتا است، نه کل دانشگاه."""
    columns = await conn.run_sync(_columns, "studentgroup")
    if not columns:
        return
    dialect = conn.dialect.name
    if dialect == "sqlite":
        indexes = await conn.run_sync(lambda c: inspect(c).get_indexes("studentgroup"))
        for idx in indexes:
            if idx.get("name") == "ix_studentgroup_code" and idx.get("unique"):
                await conn.execute(text("DROP INDEX ix_studentgroup_code"))
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_studentgroup_code ON studentgroup (code)")
        )
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_studentgroup_program_code "
                "ON studentgroup (program_id, code)"
            )
        )
    elif dialect == "postgresql":
        await conn.execute(text("ALTER TABLE studentgroup DROP CONSTRAINT IF EXISTS studentgroup_code_key"))
        await conn.execute(text("DROP INDEX IF EXISTS ix_studentgroup_code"))
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_studentgroup_code ON studentgroup (code)")
        )
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_studentgroup_program_code "
                "ON studentgroup (program_id, code)"
            )
        )


async def _section_group_partition_columns(conn) -> None:
    columns = await conn.run_sync(_columns, "section_group")
    if not columns:
        return
    if "subgroup_index" not in columns:
        await conn.execute(
            text("ALTER TABLE section_group ADD COLUMN subgroup_index INTEGER NOT NULL DEFAULT 0")
        )
    if "subgroup_count" not in columns:
        await conn.execute(
            text("ALTER TABLE section_group ADD COLUMN subgroup_count INTEGER NOT NULL DEFAULT 1")
        )


async def _course_catalog_columns(conn) -> None:
    columns = await conn.run_sync(_columns, "course")
    if not columns:
        return
    additions = [
        ("department_code", "VARCHAR NOT NULL DEFAULT ''"),
        ("degree_level", "VARCHAR NOT NULL DEFAULT ''"),
        ("course_type", "VARCHAR NOT NULL DEFAULT ''"),
        ("course_mode", "VARCHAR NOT NULL DEFAULT 'عادی'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("is_schedulable", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ]
    for col, ddl in additions:
        if col not in columns:
            await conn.execute(text(f"ALTER TABLE course ADD COLUMN {col} {ddl}"))


async def _user_teacher_link(conn) -> None:
    columns = await conn.run_sync(_columns, "app_user")
    if columns and "teacher_id" not in columns:
        await conn.execute(
            text("ALTER TABLE app_user ADD COLUMN teacher_id INTEGER REFERENCES teacher (id)")
        )


async def _user_must_change_password(conn) -> None:
    columns = await conn.run_sync(_columns, "app_user")
    if columns and "must_change_password" not in columns:
        await conn.execute(
            text("ALTER TABLE app_user ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE")
        )


def _columns(sync_conn, table: str) -> set[str]:
    inspector = inspect(sync_conn)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


async def _sqlite(conn) -> None:
    columns = await conn.run_sync(_columns, "teacher")
    if not columns:
        return
    await conn.execute(text("PRAGMA foreign_keys=OFF"))
    if "first_name" not in columns:
        # `code` در نسخهٔ قبلی NOT NULL بود و SQLite آن را شل نمی‌کند.
        await conn.execute(text(_TEACHER_DDL_SQLITE))
        await conn.execute(
            text(
                "INSERT INTO teacher__new "
                "(id, first_name, last_name, name, code, national_code, department, faculty_id,"
                " max_sessions_per_week, is_active, created_at) "
                "SELECT id, '', '', name, code, NULL, '', faculty_id,"
                " max_sessions_per_week, is_active, created_at FROM teacher"
            )
        )
        await conn.execute(text("DROP TABLE teacher"))
        await conn.execute(text("ALTER TABLE teacher__new RENAME TO teacher"))
        # جدول از نو ساخته شد و ستون‌های جدید را دارد؛ ALTER دوباره خطا می‌دهد.
        columns = columns | {
            "first_name", "last_name", "national_code", "department",
            "rank", "employment", "email", "mobile",
        }
    if "department" not in columns:
        await conn.execute(
            text("ALTER TABLE teacher ADD COLUMN department VARCHAR NOT NULL DEFAULT ''")
        )
    # اطلاعات تکمیلی گزارش ۱۱۳۱؛ در نسخه‌های قدیمی وجود ندارند.
    for column in ("rank", "employment", "email", "mobile"):
        if column not in columns:
            await conn.execute(text(f"ALTER TABLE teacher ADD COLUMN {column} VARCHAR"))
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_teacher_department ON teacher (department)")
    )
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS ix_teacher_code ON teacher (code)")
    )
    await conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_teacher_national_code"
            " ON teacher (national_code)"
        )
    )
    for column in ("name", "first_name", "last_name"):
        await conn.execute(
            text(f"CREATE INDEX IF NOT EXISTS ix_teacher_{column} ON teacher ({column})")
        )

    cohort_columns = await conn.run_sync(_columns, "cohort_course")
    if cohort_columns and "teacher_id" not in cohort_columns:
        await conn.execute(
            text("ALTER TABLE cohort_course ADD COLUMN teacher_id INTEGER REFERENCES teacher (id)")
        )
    if cohort_columns:
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_cohort_course_teacher_id"
                " ON cohort_course (teacher_id)"
            )
        )

    rows = (
        await conn.execute(text("SELECT id, name FROM teacher WHERE first_name = ''"))
    ).all()
    for teacher_id, full_name in rows:
        first, last = split_full_name(full_name or "")
        await conn.execute(
            text("UPDATE teacher SET first_name = :f, last_name = :l WHERE id = :i"),
            {"f": first, "l": last, "i": teacher_id},
        )
    await conn.execute(text("PRAGMA foreign_keys=ON"))


_TEACHER_COURSE_DDL_SQLITE = """
CREATE TABLE teacher_course__new (
    project_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    PRIMARY KEY (project_id, teacher_id, course_id),
    FOREIGN KEY(project_id) REFERENCES project (id),
    FOREIGN KEY(teacher_id) REFERENCES teacher (id),
    FOREIGN KEY(course_id) REFERENCES course (id)
)
"""


async def _sqlite_term_scoped(conn) -> None:
    """`teacher_course` را ترم‌محور می‌کند و ستون‌های تازه را اضافه می‌کند."""
    await conn.execute(text("PRAGMA foreign_keys=OFF"))
    course_columns = await conn.run_sync(_columns, "teacher_course")
    if course_columns and "project_id" not in course_columns:
        await conn.execute(text(_TEACHER_COURSE_DDL_SQLITE))
        await conn.execute(
            text(
                "INSERT INTO teacher_course__new (project_id, teacher_id, course_id) "
                "SELECT COALESCE((SELECT MIN(id) FROM project), 0), teacher_id, course_id "
                "FROM teacher_course"
            )
        )
        await conn.execute(text("DROP TABLE teacher_course"))
        await conn.execute(text("ALTER TABLE teacher_course__new RENAME TO teacher_course"))
    if course_columns:
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_teacher_course_teacher_id"
                " ON teacher_course (teacher_id)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_teacher_course_course_id"
                " ON teacher_course (course_id)"
            )
        )

    user_columns = await conn.run_sync(_columns, "app_user")
    if user_columns and "department" not in user_columns:
        await conn.execute(
            text("ALTER TABLE app_user ADD COLUMN department VARCHAR NOT NULL DEFAULT ''")
        )
    if user_columns:
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_app_user_department ON app_user (department)")
        )
    section_columns = await conn.run_sync(_columns, "section")
    if section_columns and "is_schedulable" not in section_columns:
        await conn.execute(
            text("ALTER TABLE section ADD COLUMN is_schedulable BOOLEAN NOT NULL DEFAULT 1")
        )
    await conn.execute(text("PRAGMA foreign_keys=ON"))


async def _postgres(conn) -> None:
    await conn.execute(text("ALTER TABLE teacher ADD COLUMN IF NOT EXISTS first_name VARCHAR DEFAULT ''"))
    await conn.execute(text("ALTER TABLE teacher ADD COLUMN IF NOT EXISTS last_name VARCHAR DEFAULT ''"))
    await conn.execute(text("ALTER TABLE teacher ADD COLUMN IF NOT EXISTS national_code VARCHAR"))
    await conn.execute(
        text("ALTER TABLE teacher ADD COLUMN IF NOT EXISTS department VARCHAR DEFAULT ''")
    )
    for column in ("rank", "employment", "email", "mobile"):
        await conn.execute(text(f"ALTER TABLE teacher ADD COLUMN IF NOT EXISTS {column} VARCHAR"))
    await conn.execute(text("UPDATE teacher SET department = '' WHERE department IS NULL"))
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_teacher_department ON teacher (department)")
    )
    await conn.execute(text("UPDATE teacher SET first_name = '' WHERE first_name IS NULL"))
    await conn.execute(text("UPDATE teacher SET last_name = '' WHERE last_name IS NULL"))
    await conn.execute(text("ALTER TABLE teacher ALTER COLUMN code DROP NOT NULL"))
    await conn.execute(
        text(
            "ALTER TABLE section ADD COLUMN IF NOT EXISTS is_schedulable BOOLEAN NOT NULL DEFAULT TRUE"
        )
    )
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_teacher_code ON teacher (code)"))
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS ix_teacher_national_code ON teacher (national_code)")
    )
    await conn.execute(
        text("ALTER TABLE cohort_course ADD COLUMN IF NOT EXISTS teacher_id INTEGER REFERENCES teacher (id)")
    )
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_cohort_course_teacher_id ON cohort_course (teacher_id)")
    )
    await conn.execute(
        text(
            "ALTER TABLE teacher_course ADD COLUMN IF NOT EXISTS project_id INTEGER "
            "REFERENCES project (id)"
        )
    )
    await conn.execute(
        text(
            "UPDATE teacher_course SET project_id = (SELECT MIN(id) FROM project) "
            "WHERE project_id IS NULL"
        )
    )
    await conn.execute(text("ALTER TABLE teacher_course DROP CONSTRAINT IF EXISTS teacher_course_pkey"))
    await conn.execute(
        text(
            "UPDATE teacher_course SET project_id = 0 WHERE project_id IS NULL"
        )
    )
    await conn.execute(text("ALTER TABLE teacher_course ALTER COLUMN project_id SET NOT NULL"))
    await conn.execute(
        text("ALTER TABLE teacher_course ADD PRIMARY KEY (project_id, teacher_id, course_id)")
    )
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_teacher_course_teacher_id ON teacher_course (teacher_id)")
    )
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_teacher_course_course_id ON teacher_course (course_id)")
    )
    await conn.execute(
        text("ALTER TABLE app_user ADD COLUMN IF NOT EXISTS department VARCHAR NOT NULL DEFAULT ''")
    )
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_app_user_department ON app_user (department)")
    )
    rows = (await conn.execute(text("SELECT id, name FROM teacher WHERE first_name = ''"))).all()
    for teacher_id, full_name in rows:
        first, last = split_full_name(full_name or "")
        await conn.execute(
            text("UPDATE teacher SET first_name = :f, last_name = :l WHERE id = :i"),
            {"f": first, "l": last, "i": teacher_id},
        )