"""Preserve existing term selections; null means inherit."""
from alembic import op
import sqlalchemy as sa

revision = 'f12a810bc902'
down_revision = 'f12a810bc901'
branch_labels = depends_on = None


def upgrade():
    # Old installations created term_course via create_all, not Alembic.
    if not sa.inspect(op.get_bind()).has_table('term_course'):
        op.create_table('term_course',
                        sa.Column('project_id', sa.Integer, sa.ForeignKey('project.id'), primary_key=True),
                        sa.Column('course_id', sa.Integer, sa.ForeignKey('course.id'), primary_key=True),
                        sa.Column('selected_by', sa.Integer, sa.ForeignKey('app_user.id')),
                        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
        op.create_index('ix_term_course_course_id', 'term_course', ['course_id'])
    with op.batch_alter_table('term_course') as batch:
        batch.add_column(sa.Column('required_room_type', sa.String(64)))
        batch.create_foreign_key('fk_term_course_room_kind', 'room_kind', ['required_room_type'], ['code'])


def downgrade():
    with op.batch_alter_table('term_course') as batch:
        batch.drop_constraint('fk_term_course_room_kind', type_='foreignkey')
        batch.drop_column('required_room_type')
