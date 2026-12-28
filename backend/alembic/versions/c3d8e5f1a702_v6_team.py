"""v6: shared cases and the activity log

Revision ID: c3d8e5f1a702
Revises: a91c4d70be52
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c3d8e5f1a702"
down_revision = "a91c4d70be52"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "case_shares",
        sa.Column(
            "job_id", sa.Text(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("username", sa.Text(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("idx_case_shares_username", "case_shares", ["username"])
    op.create_table(
        "activity",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("at", sa.Text(), nullable=False),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target", sa.Text(), nullable=False, server_default=""),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("ip", sa.Text(), nullable=False, server_default=""),
        sa.Column("chain", sa.Integer(), nullable=False),
        sa.Column("seal", sa.Text(), nullable=False),
    )
    op.create_index("idx_activity_chain", "activity", ["chain", "id"])


def downgrade() -> None:
    op.drop_index("idx_activity_chain", table_name="activity")
    op.drop_table("activity")
    op.drop_index("idx_case_shares_username", table_name="case_shares")
    op.drop_table("case_shares")
