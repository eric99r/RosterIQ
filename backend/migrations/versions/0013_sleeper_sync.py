"""Add roster source provenance and observed waiver state.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("roster_snapshots", "roster_import_attempts"):
        op.add_column(
            table, sa.Column("source", sa.String(20), server_default="manual", nullable=False)
        )
    op.add_column("roster_snapshot_teams", sa.Column("waiver_state", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("roster_snapshot_teams", "waiver_state")
    for table in ("roster_import_attempts", "roster_snapshots"):
        op.drop_column(table, "source")
