"""Whole-unit NFL defense identities and team game observations."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nfl_defenses",
        sa.Column("team", sa.String(10), primary_key=True),
        sa.Column(
            "asset_id", sa.Uuid(), sa.ForeignKey("fantasy_assets.id"), nullable=False, unique=True
        ),
        sa.Column("name", sa.String(150), nullable=False),
    )
    op.create_table(
        "nfl_defense_logs",
        sa.Column("team", sa.String(10), sa.ForeignKey("nfl_defenses.team"), primary_key=True),
        sa.Column("game_id", sa.String(100), sa.ForeignKey("nfl_games.game_id"), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("season_type", sa.String(4), nullable=False),
        sa.Column("week", sa.Integer(), nullable=False),
        sa.Column("opponent", sa.String(10), nullable=False),
        sa.Column("stats", sa.JSON(), nullable=False),
    )
    op.create_index("ix_defense_logs_season_type", "nfl_defense_logs", ["season", "season_type"])


def downgrade():
    op.drop_table("nfl_defense_logs")
    op.drop_table("nfl_defenses")
