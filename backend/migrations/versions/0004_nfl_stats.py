"""NFL source athletes, schedules and weekly game logs."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nfl_athletes",
        sa.Column("gsis_id", sa.String(100), primary_key=True),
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
        "nfl_games",
        sa.Column("game_id", sa.String(100), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("season_type", sa.String(4), nullable=False),
        sa.Column("week", sa.Integer(), nullable=False),
        sa.Column("gameday", sa.Date(), nullable=False),
        sa.Column("home_team", sa.String(10), nullable=False),
        sa.Column("away_team", sa.String(10), nullable=False),
        sa.Column("home_score", sa.Integer()),
        sa.Column("away_score", sa.Integer()),
    )
    op.create_index("ix_nfl_games_season", "nfl_games", ["season"])
    op.create_table(
        "nfl_logs",
        sa.Column(
            "gsis_id", sa.String(100), sa.ForeignKey("nfl_athletes.gsis_id"), primary_key=True
        ),
        sa.Column("game_id", sa.String(100), sa.ForeignKey("nfl_games.game_id"), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("season_type", sa.String(4), nullable=False),
        sa.Column("week", sa.Integer(), nullable=False),
        sa.Column("team", sa.String(10), nullable=False),
        sa.Column("opponent", sa.String(10), nullable=False),
        sa.Column("position", sa.String(10), nullable=False),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.UniqueConstraint("gsis_id", "season", "season_type", "week", name="uq_nfl_week"),
    )
    op.create_index("ix_nfl_logs_season_type", "nfl_logs", ["season", "season_type"])


def downgrade():
    op.drop_table("nfl_logs")
    op.drop_table("nfl_games")
    op.drop_table("nfl_athletes")
