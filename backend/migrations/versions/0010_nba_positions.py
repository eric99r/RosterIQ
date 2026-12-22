"""Keep fantasy positions by ESPN ID and season alongside raw box scores."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nba_positions",
        sa.Column(
            "espn_id", sa.String(100), sa.ForeignKey("nba_athletes.espn_id"), primary_key=True
        ),
        sa.Column("season", sa.Integer(), primary_key=True),
        sa.Column("positions", sa.String(20), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("nba_positions")
