"""Store dated provider roster evidence alongside the catalog."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("players", sa.Column("roster_team", sa.String(50)))
    op.add_column("players", sa.Column("provider_status", sa.String(100)))
    op.add_column("players", sa.Column("provider_active", sa.Boolean()))
    op.add_column("players", sa.Column("roster_observed_at", sa.DateTime(timezone=True)))
    op.add_column("players", sa.Column("roster_fetched_at", sa.DateTime(timezone=True)))
    op.add_column("players", sa.Column("roster_present", sa.Boolean()))
    op.add_column("players", sa.Column("nflverse_roster", sa.JSON()))


def downgrade():
    for name in (
        "nflverse_roster",
        "roster_present",
        "roster_fetched_at",
        "roster_observed_at",
        "provider_active",
        "provider_status",
        "roster_team",
    ):
        op.drop_column("players", name)
