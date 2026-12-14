"""add journal service support

Revision ID: 7c2a91e4d5b8
Revises: b2fccbd0043a
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "7c2a91e4d5b8"
down_revision: str | Sequence[str] | None = "b2fccbd0043a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    journal_columns = {column["name"] for column in inspector.get_columns("journals")}
    if "sumber" not in journal_columns:
        op.add_column(
            "journals",
            sa.Column(
                "sumber",
                sa.Enum("MANUAL", "AI_AGENT", name="journal_source"),
                nullable=False,
                server_default="MANUAL",
            ),
        )
    if "numbering_mode" not in journal_columns:
        op.add_column(
            "journals",
            sa.Column(
                "numbering_mode",
                sa.Enum("AUTO", "MANUAL", name="journal_number_mode"),
                nullable=False,
                server_default="MANUAL",
            ),
        )

    existing_tables = set(inspector.get_table_names())
    if "journal_code_sequences" not in existing_tables:
        op.create_table(
            "journal_code_sequences",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("tanggal_pembuatan", sa.Date(), nullable=False),
            sa.Column("tipe_kode", sa.String(length=3), nullable=False),
            sa.Column("last_value", sa.Integer(), nullable=False),
            sa.CheckConstraint(
                "`last_value` >= 0",
                name=op.f("ck_journal_code_sequences_nonnegative_last_value"),
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_code_sequences")),
            sa.UniqueConstraint(
                "tanggal_pembuatan",
                "tipe_kode",
                name="uq_journal_code_sequences_date_type",
            ),
            mysql_charset="utf8mb4",
            mysql_engine="InnoDB",
        )
    if "journal_idempotencies" not in existing_tables:
        op.create_table(
            "journal_idempotencies",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("operation", sa.String(length=30), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("payload_hash", sa.String(length=64), nullable=False),
            sa.Column("response_json", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(),
                server_default=sa.text("CURRENT_TIMESTAMP"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                name=op.f("fk_journal_idempotencies_user_id_users"),
                ondelete="RESTRICT",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_idempotencies")),
            sa.UniqueConstraint(
                "user_id",
                "operation",
                "idempotency_key",
                name="uq_journal_idempotencies_user_operation_key",
            ),
            mysql_charset="utf8mb4",
            mysql_engine="InnoDB",
        )


def downgrade() -> None:
    op.drop_table("journal_idempotencies")
    op.drop_table("journal_code_sequences")
    op.drop_column("journals", "numbering_mode")
    op.drop_column("journals", "sumber")

