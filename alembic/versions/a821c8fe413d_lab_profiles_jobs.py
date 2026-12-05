"""Phase 3 lab profiles and persisted jobs.

Revision ID: a821c8fe413d
Revises: c410b219ec18
"""
from alembic import op
import sqlalchemy as sa

revision = "a821c8fe413d"
down_revision = "c410b219ec18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("lab_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("prediction_id", sa.Integer(), sa.ForeignKey("pass_predictions.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("label", sa.String(32), nullable=False),
        sa.Column("scenario", sa.String(32), nullable=False),
        sa.Column("lab_base_hz", sa.Float(), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("points", sa.JSON(), nullable=False),
    )
    op.create_index("ix_lab_profiles_prediction_id", "lab_profiles", ["prediction_id"])
    op.create_table("lab_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile_id", sa.Integer(), sa.ForeignKey("lab_profiles.id"), nullable=False),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("requested", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_lab_jobs_profile_id", "lab_jobs", ["profile_id"])
    op.create_index("ix_lab_jobs_status", "lab_jobs", ["status"])


def downgrade() -> None:
    raise RuntimeError("Phase 3 profiles and hardware-job evidence are retained; restore a verified backup to downgrade.")
