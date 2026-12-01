"""Persist import attempts without altering existing catalog data."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("dataset", sa.String(50), nullable=False),
        sa.Column("scope", sa.String(100), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "RUNNING",
                "SUCCEEDED",
                "FAILED",
                "PARTIAL",
                "INTERRUPTED",
                native_enum=False,
                create_constraint=True,
                name="import_status",
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("source_as_of", sa.DateTime(timezone=True)),
        sa.Column("fetched_at", sa.DateTime(timezone=True)),
        sa.Column("snapshot_at", sa.DateTime(timezone=True)),
        sa.Column("fetch_mode", sa.String(20), nullable=False),
        sa.Column("snapshot_sha256", sa.String(64)),
        sa.Column("rows_seen", sa.Integer(), nullable=False),
        sa.Column("rows_written", sa.Integer(), nullable=False),
        sa.Column("rows_skipped", sa.Integer(), nullable=False),
        sa.Column("error_summary", sa.String(200)),
        sa.PrimaryKeyConstraint("id", name="pk_import_runs"),
        sa.CheckConstraint(
            "rows_seen >= 0 AND rows_written >= 0 AND rows_skipped >= 0", name="counts"
        ),
    )
    op.create_index(
        "ix_import_runs_scope_started", "import_runs", ["source", "dataset", "scope", "started_at"]
    )


def downgrade() -> None:
    op.drop_table("import_runs")
