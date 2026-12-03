"""NBA source identities and historical box scores."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nba_athletes",
        sa.Column("espn_id", sa.String(100), primary_key=True),
        sa.Column(
            "identity_id",
            sa.Uuid(),
            sa.ForeignKey("provider_identities.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("name", sa.String(150), nullable=False),
    )
    op.create_table(
        "nba_logs",
        sa.Column(
            "espn_id", sa.String(100), sa.ForeignKey("nba_athletes.espn_id"), primary_key=True
        ),
        sa.Column("game_id", sa.String(100), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("season_type", sa.String(4), nullable=False),
        sa.Column("gameday", sa.Date(), nullable=False),
        sa.Column("team", sa.String(10), nullable=False),
        sa.Column("opponent", sa.String(10), nullable=False),
        sa.Column("position", sa.String(10), nullable=False),
        sa.Column("did_not_play", sa.Boolean(), nullable=True),
        sa.Column("starter", sa.Boolean(), nullable=True),
        sa.Column("reason", sa.String(250), nullable=True),
        sa.Column("stats", sa.JSON(), nullable=False),
    )
    op.create_index("ix_nba_logs_season_type", "nba_logs", ["season", "season_type"])


def downgrade():
    op.drop_table("nba_logs")
    op.drop_table("nba_athletes")
