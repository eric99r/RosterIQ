"""Keep verified NBA schedule tipoff timestamps."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("nba_games", sa.Column("starts_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("nba_games", "starts_at")
