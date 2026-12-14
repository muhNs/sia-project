"""add ai agent threads

Revision ID: e6a4c2f90b13
Revises: d418f0c6a7b2
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "e6a4c2f90b13"
down_revision: str | Sequence[str] | None = "d418f0c6a7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_threads",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default="PROCESSING", nullable=False
        ),
        sa.Column(
            "proposal_version", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("saved_journals", sa.JSON(none_as_null=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_threads_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_threads")),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_ai_agent_threads_user_id_updated_at",
        "ai_agent_threads",
        ["user_id", "updated_at"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_ai_agent_threads_user_id_users",
        "ai_agent_threads",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_ai_agent_threads_user_id_updated_at", table_name="ai_agent_threads"
    )
    op.drop_table("ai_agent_threads")
