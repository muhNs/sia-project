"""Add branch-owned journal references."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import VARCHAR

revision = "06bf43e1a2c8"
down_revision = "d39f5c27aa18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "journal_references",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("branch_id", sa.BigInteger(), nullable=False),
        sa.Column("source_journal_code", VARCHAR(120, collation="utf8mb4_bin"), nullable=False),
        sa.Column("transaction_date", sa.Date()),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("source_filename", sa.String(255), nullable=False),
        sa.Column("source_sheet", sa.String(128)),
        sa.Column("status", VARCHAR(8, collation="utf8mb4_bin"), server_default="ACTIVE", nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Integer()),
        sa.Column("created_at", sa.TIMESTAMP(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(), server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE') AND status = UPPER(status)", name="status"),
        sa.Index("uq_journal_references_branch_hash", "branch_id", "content_hash", unique=True),
        sa.Index("ix_journal_references_branch_status_id", "branch_id", "status", "id"),
        sa.Index("ix_journal_references_branch_source_date", "branch_id", "source_journal_code", "transaction_date"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    if op.get_context().as_sql or op.get_bind().scalar(sa.text("SELECT 1 FROM journal_references LIMIT 1")):
        raise RuntimeError("Downgrade memerlukan tabel journal_references yang kosong.")
    op.drop_table("journal_references")
