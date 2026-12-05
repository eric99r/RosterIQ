"""NBA schedule with explicit source game statuses; existing logs remain intact."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nba_games",
        sa.Column("game_id", sa.String(100), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("season_type", sa.String(4), nullable=False),
        sa.Column("gameday", sa.Date(), nullable=False),
        sa.Column("home_team", sa.String(10), nullable=False),
        sa.Column("away_team", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source_status", sa.String(100), nullable=False),
    )
    op.create_index("ix_nba_games_season", "nba_games", ["season"])


def downgrade():
    op.drop_table("nba_games")
