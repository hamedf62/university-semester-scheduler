"""ستون‌های تکمیلی استاد از گزارش ۱۱۳۱ گلستان (مرتبه، وضعیت استخدام، تماس).

گزارش ۱۱۳۱ این چهار فیلد را برمی‌گرداند و پیش‌تر دور ریخته می‌شد. همه اختیاری
و nullable هستند تا رکوردهای دستی موجود و پایگاه‌داده‌های قدیمی سالم بمانند.
جدول‌های در حال اجرا با `ensure_schema` هم به‌روز می‌شوند؛ این فایل مسیر
alembic است.

Revision ID: f12a810bc905
Revises: f12a810bc904
Create Date: 2026-12-14 10:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f12a810bc905"
down_revision: Union[str, Sequence[str], None] = "f12a810bc904"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("rank", "employment", "email", "mobile")


def upgrade() -> None:
    with op.batch_alter_table("teacher") as batch_op:
        for column in _COLUMNS:
            batch_op.add_column(sa.Column(column, sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("teacher") as batch_op:
        for column in _COLUMNS:
            batch_op.drop_column(column)
