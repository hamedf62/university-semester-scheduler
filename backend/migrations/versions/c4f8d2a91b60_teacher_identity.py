"""teacher identity + term teachers

استاد دیگر با شمارهٔ ساختگی T0001 شناخته نمی‌شود: نام و نام خانوادگی جدا،
شمارهٔ استادی گلستان و کد ملی یکتا (هر دو اختیاری، دست‌کم یکی الزامی)،
و فهرست «اساتید این ترم» در project_teacher. هر گروه درس هم استاد الزامی
دارد (cohort_course.teacher_id).

Revision ID: c4f8d2a91b60
Revises: 9b1d4f7c2a10
Create Date: 2026-11-24 16:20:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "c4f8d2a91b60"
down_revision: Union[str, Sequence[str], None] = "9b1d4f7c2a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "teacher",
        sa.Column("first_name", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=""),
    )
    op.add_column(
        "teacher",
        sa.Column("last_name", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=""),
    )
    op.add_column(
        "teacher", sa.Column("national_code", sqlmodel.sql.sqltypes.AutoString(), nullable=True)
    )
    with op.batch_alter_table("teacher") as batch:
        batch.alter_column("code", existing_type=sa.String(), nullable=True)
    op.create_index("ix_teacher_first_name", "teacher", ["first_name"])
    op.create_index("ix_teacher_last_name", "teacher", ["last_name"])
    op.create_index("ix_teacher_national_code", "teacher", ["national_code"], unique=True)


    op.add_column(
        "cohort_course", sa.Column("teacher_id", sa.Integer(), nullable=True)
    )
    with op.batch_alter_table("cohort_course") as batch:
        batch.create_foreign_key("fk_cohort_course_teacher", "teacher", ["teacher_id"], ["id"])
    op.create_index("ix_cohort_course_teacher_id", "cohort_course", ["teacher_id"])

    op.create_table(
        "project_teacher",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("teacher_id", sa.Integer(), nullable=False),
        sa.Column("max_sessions_per_week", sa.Integer(), nullable=True),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=""),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"]),
        sa.ForeignKeyConstraint(["teacher_id"], ["teacher.id"]),
        sa.PrimaryKeyConstraint("project_id", "teacher_id"),
    )


def downgrade() -> None:
    op.drop_table("project_teacher")
    op.drop_index("ix_cohort_course_teacher_id", table_name="cohort_course")
    with op.batch_alter_table("cohort_course") as batch:
        batch.drop_constraint("fk_cohort_course_teacher", type_="foreignkey")
    op.drop_column("cohort_course", "teacher_id")

    op.drop_index("ix_teacher_national_code", table_name="teacher")
    op.drop_index("ix_teacher_last_name", table_name="teacher")
    op.drop_index("ix_teacher_first_name", table_name="teacher")
    with op.batch_alter_table("teacher") as batch:
        batch.alter_column("code", existing_type=sa.String(), nullable=False)
    op.drop_column("teacher", "national_code")
    op.drop_column("teacher", "last_name")
    op.drop_column("teacher", "first_name")