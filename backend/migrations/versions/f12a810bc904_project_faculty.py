"""Add optional faculty_id to project for faculty-level planning.

Revision ID: f12a810bc904
Revises: f12a810bc903
Create Date: 2026-12-13 22:05:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f12a810bc904"
down_revision: Union[str, Sequence[str], None] = "f12a810bc903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("project") as batch_op:
        batch_op.add_column(sa.Column("faculty_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_project_faculty_id", ["faculty_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_project_faculty_id", "faculty", ["faculty_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("project") as batch_op:
        batch_op.drop_constraint("fk_project_faculty_id", type_="foreignkey")
        batch_op.drop_index("ix_project_faculty_id")
        batch_op.drop_column("faculty_id")
