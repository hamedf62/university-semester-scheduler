"""Default existing project policies to an empty object."""
from alembic import op
import sqlalchemy as sa

revision = 'f12a810bc903'
down_revision = 'f12a810bc902'
branch_labels = depends_on = None


def upgrade():
    op.add_column('project', sa.Column('policy_json', sa.String(), nullable=False, server_default='{}'))


def downgrade():
    op.drop_column('project', 'policy_json')
