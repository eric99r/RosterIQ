"""Keep the observed ESPN NFL scoring period with each roster snapshot."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("roster_snapshots", sa.Column("roster_period", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("roster_snapshots", "roster_period")
