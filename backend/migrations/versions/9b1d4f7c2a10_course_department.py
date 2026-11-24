"""course.department

گروه آموزشی درس برای فیلتر و نمای هفتگی دانشکده. در فایل گلستان این ستون
«گروه آموزشي درس» است و بدون آن ۱٬۱۲۲ گروه درس غیرقابل مرور می‌شوند.

Revision ID: 9b1d4f7c2a10
Revises: 6a67ea433b3a
Create Date: 2026-11-24 10:05:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "9b1d4f7c2a10"
down_revision: Union[str, Sequence[str], None] = "6a67ea433b3a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "course",
        sa.Column("department", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=""),
    )
    op.create_index(op.f("ix_course_department"), "course", ["department"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_course_department"), table_name="course")
    op.drop_column("course", "department")