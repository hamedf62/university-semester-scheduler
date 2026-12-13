"""Replace the closed room enum with a seeded vocabulary."""
from alembic import op
import sqlalchemy as sa

revision = 'f12a810bc901'
down_revision = 'e71b3c5d90af'
branch_labels = depends_on = None

SEEDS = {'normal':'آموزشی', 'computer_site':'سایت کامپیوتر', 'lab':'آزمایشگاه',
         'workshop':'کارگاه عمومی', 'gallery':'گالری', 'gym':'سالن ورزشی',
         'painting':'کارگاه نقاشی', 'welding':'کارگاه جوشکاری', 'electrical':'کارگاه برق'}
LEGACY = ('normal', 'computer_site', 'lab', 'workshop', 'gallery')
FIELDS = [('classroom', 'type'), ('course', 'required_room_type'), ('section', 'required_room_type')]


def validate(table, expression, allowed):
    values = op.get_bind().execute(sa.text(f'SELECT DISTINCT {expression} FROM {table}')).scalars()
    for value in values:
        if value is not None and value not in allowed:
            raise RuntimeError(f'{table}: unsupported room kind {value!r}')


def upgrade():
    for table, col in FIELDS:
        validate(table, f'lower(cast({col} as varchar))', SEEDS)
    # Historical create_all databases have all roles; the Alembic baseline did not.
    if op.get_bind().dialect.name == 'postgresql':
        op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'DEPARTMENT_HEAD'")
        op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'TEACHER'")
    kinds = op.create_table('room_kind', sa.Column('code', sa.String(64), primary_key=True),
                            sa.Column('label', sa.String(100), nullable=False),
                            sa.Column('is_active', sa.Boolean(), nullable=False))
    op.bulk_insert(kinds, [dict(code=k, label=v, is_active=True) for k, v in SEEDS.items()])
    for table, col in FIELDS:
        op.add_column(table, sa.Column('kind_new', sa.String(64)))
        op.execute(f'UPDATE {table} SET kind_new=lower(cast({col} as varchar))')
        if op.get_bind().scalar(sa.text(f'SELECT count(*) FROM {table} WHERE {col} IS NOT NULL AND kind_new IS NULL')):
            raise RuntimeError(f'{table}: incomplete room kind conversion')
        with op.batch_alter_table(table) as batch:
            batch.drop_column(col)
            batch.alter_column('kind_new', new_column_name=col, existing_type=sa.String(64), nullable=table=='section')
        with op.batch_alter_table(table) as batch:
            batch.create_foreign_key(f'fk_{table}_room_kind', 'room_kind', [col], ['code'])


def downgrade():
    validate('room_kind', 'code', SEEDS)
    postgres = op.get_bind().dialect.name == 'postgresql'
    enum = sa.Enum(*(k.upper() for k in LEGACY), name='roomtype')
    for table, col in FIELDS:
        validate(table, col, LEGACY)
    for table, col in FIELDS:
        op.add_column(table, sa.Column('legacy_kind', enum))
        expression = f'upper({col})'
        if postgres:
            expression = f'cast({expression} as roomtype)'
        op.execute(f'UPDATE {table} SET legacy_kind={expression}')
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f'fk_{table}_room_kind', type_='foreignkey')
            batch.drop_column(col)
            batch.alter_column('legacy_kind', new_column_name=col, existing_type=enum, nullable=table=='section')
    op.drop_table('room_kind')
