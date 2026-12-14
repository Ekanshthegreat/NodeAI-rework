"""Index the active lease recovery scan."""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('mission_lease_expiry', 'missions', ['lease_until', 'id'],
                    postgresql_where=sa.text("state IN ('dispatching','running')"))


def downgrade():
    op.drop_index('mission_lease_expiry', table_name='missions')
