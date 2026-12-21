"""Store NFL team-game opportunity counts and their import provenance."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "nfl_team_opportunities",
        sa.Column("team", sa.String(10), primary_key=True),
        sa.Column("game_id", sa.String(100), sa.ForeignKey("nfl_games.game_id"), primary_key=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer()),
        sa.Column("carries", sa.Integer()),
        sa.Column("targets", sa.Integer()),
        sa.Column("import_run_id", sa.Uuid(), sa.ForeignKey("import_runs.id"), nullable=False),
    )
    op.create_index("ix_nfl_team_opportunities_season", "nfl_team_opportunities", ["season"])


def downgrade():
    op.drop_index("ix_nfl_team_opportunities_season", table_name="nfl_team_opportunities")
    op.drop_table("nfl_team_opportunities")
