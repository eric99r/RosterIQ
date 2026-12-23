"""Add private immutable roster snapshots and sync history."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "roster_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("managed_team_id", sa.Uuid(), sa.ForeignKey("managed_teams.id"), nullable=False),
        sa.Column(
            "settings_version_id",
            sa.Uuid(),
            sa.ForeignKey("league_settings_versions.id"),
            nullable=False,
        ),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column("source_as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "applied_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("managed_team_id", "fingerprint", name="uq_roster_snapshot_replay"),
        sa.UniqueConstraint(
            "managed_team_id", "source_as_of", "scope", name="uq_roster_snapshot_time"
        ),
        sa.CheckConstraint("scope IN ('team', 'league')", name="roster_scope"),
    )
    op.create_index("ix_roster_snapshots_managed_team_id", "roster_snapshots", ["managed_team_id"])
    op.create_table(
        "roster_snapshot_teams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("roster_snapshots.id"), nullable=False),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("fantasy_teams.id"), nullable=False),
        sa.Column("imported_name", sa.String(150)),
        sa.UniqueConstraint("snapshot_id", "team_id", name="uq_snapshot_team"),
    )
    op.create_table(
        "roster_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "snapshot_team_id", sa.Uuid(), sa.ForeignKey("roster_snapshot_teams.id"), nullable=False
        ),
        sa.Column("identity_id", sa.Uuid(), sa.ForeignKey("provider_identities.id")),
        sa.Column("asset_id_at_import", sa.Uuid(), sa.ForeignKey("fantasy_assets.id")),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("asset_type", sa.String(20), nullable=False),
        sa.Column("provider_player_id", sa.String(100), nullable=False),
        sa.Column("imported_name", sa.String(150), nullable=False),
        sa.Column("slot", sa.String(100), nullable=False),
        sa.Column("slot_kind", sa.String(10), nullable=False),
        sa.Column("slot_index", sa.Integer(), nullable=False),
        sa.Column("eligible_positions", sa.JSON()),
        sa.Column("status", sa.String(100)),
        sa.UniqueConstraint(
            "snapshot_team_id", "provider_player_id", name="uq_roster_entry_identity"
        ),
        sa.UniqueConstraint(
            "snapshot_team_id", "slot_kind", "slot", "slot_index", name="uq_roster_entry_slot"
        ),
        sa.CheckConstraint("slot_index > 0", name="positive_slot_index"),
    )
    op.create_table(
        "roster_import_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("managed_team_id", sa.Uuid(), sa.ForeignKey("managed_teams.id"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("roster_snapshots.id")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("replayed", sa.Boolean(), nullable=False),
        sa.Column("error_summary", sa.String(150)),
        sa.CheckConstraint("status IN ('succeeded', 'failed')", name="roster_import_status"),
    )
    op.create_index(
        "ix_roster_import_attempts_managed_team_id", "roster_import_attempts", ["managed_team_id"]
    )


def downgrade():
    for table in (
        "roster_import_attempts",
        "roster_entries",
        "roster_snapshot_teams",
        "roster_snapshots",
    ):
        op.drop_table(table)
