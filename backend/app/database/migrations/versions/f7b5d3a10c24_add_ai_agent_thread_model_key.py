"""Persist the selected model for each AI Agent thread.

Revision ID: f7b5d3a10c24
Revises: e6a4c2f90b13
"""

from alembic import op
import sqlalchemy as sa

revision = "f7b5d3a10c24"
down_revision = "e6a4c2f90b13"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_agent_threads", sa.Column("model_key", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_agent_threads", "model_key")
