"""ستون‌های تکمیلی درس (کد گروه، مقطع، نوع، حالت، فعال و قابل برنامه‌ریزی)."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f12a810bc906"
down_revision: Union[str, None] = "f12a810bc905"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("course")}
    existing_idx = {i["name"] for i in inspector.get_indexes("course")}

    cols = [
        ("department_code", sa.Column("department_code", sa.String(), nullable=False, server_default="")),
        ("degree_level", sa.Column("degree_level", sa.String(), nullable=False, server_default="")),
        ("course_type", sa.Column("course_type", sa.String(), nullable=False, server_default="")),
        ("course_mode", sa.Column("course_mode", sa.String(), nullable=False, server_default="عادی")),
        ("is_active", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())),
        ("is_schedulable", sa.Column("is_schedulable", sa.Boolean(), nullable=False, server_default=sa.true())),
    ]
    for name, col in cols:
        if name not in existing_cols:
            op.add_column("course", col)

    for idx_name, col_name in [
        ("ix_course_department_code", "department_code"),
        ("ix_course_degree_level", "degree_level"),
        ("ix_course_is_active", "is_active"),
    ]:
        if idx_name not in existing_idx:
            op.create_index(idx_name, "course", [col_name], unique=False)


def downgrade() -> None:
    op.drop_index("ix_course_is_active", table_name="course")
    op.drop_index("ix_course_degree_level", table_name="course")
    op.drop_index("ix_course_department_code", table_name="course")
    op.drop_column("course", "is_schedulable")
    op.drop_column("course", "is_active")
    op.drop_column("course", "course_mode")
    op.drop_column("course", "course_type")
    op.drop_column("course", "degree_level")
    op.drop_column("course", "department_code")
