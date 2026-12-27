"""v5: evidence text and case list index

Revision ID: a91c4d70be52
Revises: e3f87b2c91d4
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "a91c4d70be52"
down_revision = "e3f87b2c91d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_chunks",
        sa.Column(
            "job_id", sa.Text(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
    )
    op.create_index("idx_jobs_user_created", "jobs", ["user_id", "created_at"])
    op.drop_index("idx_jobs_user_id", table_name="jobs")


def downgrade() -> None:
    op.create_index("idx_jobs_user_id", "jobs", ["user_id"])
    op.drop_index("idx_jobs_user_created", table_name="jobs")
    op.drop_table("evidence_chunks")
