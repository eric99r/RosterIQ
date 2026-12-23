"""Add accounts, league seasons, immutable settings versions and managed teams."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def platform_type():
    return sa.Enum(
        "YAHOO", "ESPN", "SLEEPER", native_enum=False, create_constraint=True, name="platform"
    )


def created_at():
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade():
    op.create_table(
        "platform_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("platform", platform_type(), nullable=False),
        sa.Column("external_account_id", sa.String(150), nullable=False),
        sa.Column("display_name", sa.String(150), nullable=True),
        created_at(),
        sa.UniqueConstraint("platform", "external_account_id", name="uq_platform_account"),
    )
    op.create_table(
        "league_seasons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("platform", platform_type(), nullable=False),
        sa.Column(
            "sport",
            sa.Enum("NFL", "NBA", native_enum=False, create_constraint=True, name="sport"),
            nullable=False,
        ),
        sa.Column("external_league_id", sa.String(150), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(150), nullable=True),
        created_at(),
        sa.UniqueConstraint(
            "platform", "sport", "external_league_id", "season", name="uq_league_season"
        ),
        sa.CheckConstraint("season >= 1900 AND season <= 2100", name="season_range"),
    )
    op.create_table(
        "league_settings_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "league_season_id", sa.Uuid(), sa.ForeignKey("league_seasons.id"), nullable=False
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        created_at(),
        sa.UniqueConstraint("league_season_id", "version", name="uq_league_settings_version"),
        sa.CheckConstraint("version > 0", name="positive_version"),
    )
    op.create_table(
        "fantasy_teams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "league_season_id", sa.Uuid(), sa.ForeignKey("league_seasons.id"), nullable=False
        ),
        sa.Column("external_team_id", sa.String(150), nullable=False),
        sa.Column("name", sa.String(150), nullable=True),
        created_at(),
        sa.UniqueConstraint("league_season_id", "external_team_id", name="uq_fantasy_team"),
    )
    op.create_table(
        "managed_teams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("platform_accounts.id"), nullable=False),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("fantasy_teams.id"), nullable=False),
        created_at(),
        sa.UniqueConstraint("account_id", "team_id", name="uq_managed_team"),
    )
    op.create_index("ix_managed_teams_team_id", "managed_teams", ["team_id"])


def downgrade():
    for table in (
        "managed_teams",
        "fantasy_teams",
        "league_settings_versions",
        "league_seasons",
        "platform_accounts",
    ):
        op.drop_table(table)
