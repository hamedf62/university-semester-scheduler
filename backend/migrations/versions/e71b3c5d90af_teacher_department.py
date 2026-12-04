"""teacher department (گروه آموزشی گلستان)

گزارش ۱۱۳۱ گلستان «گروه آموزشی استاد» را برمی‌گرداند؛ این ستون برای فیلتر،
تخصیص درس و بار آموزشی نگه داشته می‌شود. جدول‌های موجود با
`ensure_schema` هم در زمان اجرا به‌روز می‌شوند؛ این فایل برای مسیر alembic است.

Revision ID: e71b3c5d90af
Revises: c4f8d2a91b60
Create Date: 2026-11-28 03:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "e71b3c5d90af"
down_revision: str | Sequence[str] | None = "c4f8d2a91b60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "teacher",
        sa.Column(
            "department",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=False,
            server_default="",
        ),
    )
    op.create_index("ix_teacher_department", "teacher", ["department"])


def downgrade() -> None:
    op.drop_index("ix_teacher_department", table_name="teacher")
    op.drop_column("teacher", "department")