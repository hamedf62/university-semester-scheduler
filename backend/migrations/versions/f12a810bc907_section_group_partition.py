"""افزودن ستون‌های زیرگروه به section_group برای تقسیم متناسب ورودی‌های پرجمعیت."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f12a810bc907"
down_revision: Union[str, None] = "f12a810bc906"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("section_group")}
    if "subgroup_index" not in existing_cols:
        op.add_column(
            "section_group",
            sa.Column("subgroup_index", sa.Integer(), nullable=False, server_default="0"),
        )
    if "subgroup_count" not in existing_cols:
        op.add_column(
            "section_group",
            sa.Column("subgroup_count", sa.Integer(), nullable=False, server_default="1"),
        )


def downgrade() -> None:
    op.drop_column("section_group", "subgroup_count")
    op.drop_column("section_group", "subgroup_index")
