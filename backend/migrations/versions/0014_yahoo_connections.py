"""Store Yahoo authorization state and encrypted connection tokens."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("roster_snapshots", sa.Column("roster_date", sa.Date(), nullable=True))
    op.create_table(
        "yahoo_authorizations",
        sa.Column("state_digest", sa.String(64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "yahoo_connections",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("platform_accounts.id"), primary_key=True),
        sa.Column("access_token", sa.Text(), nullable=True),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("needs_reauth", sa.Boolean(), nullable=False),
    )


def downgrade():
    op.drop_table("yahoo_connections")
    op.drop_table("yahoo_authorizations")
    op.drop_column("roster_snapshots", "roster_date")
