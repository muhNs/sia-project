"""enforce single opening journal

Revision ID: d418f0c6a7b2
Revises: 7c2a91e4d5b8
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d418f0c6a7b2"
down_revision: str | Sequence[str] | None = "7c2a91e4d5b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    opening_count = bind.scalar(
        sa.text("SELECT COUNT(*) FROM journals WHERE jenis_jurnal = 'OPENING'")
    )
    if opening_count is not None and opening_count > 1:
        raise RuntimeError(
            "Migrasi dihentikan: ditemukan lebih dari satu jurnal OPENING. "
            "Rekonsiliasi data tanpa menghapus record sebelum mengulang migrasi."
        )

    inspector = sa.inspect(bind)
    column_names = {column["name"] for column in inspector.get_columns("journals")}
    if "opening_marker" not in column_names:
        op.add_column(
            "journals",
            sa.Column(
                "opening_marker",
                sa.Integer(),
                sa.Computed(
                    "CASE WHEN jenis_jurnal = 'OPENING' THEN 1 ELSE NULL END",
                    persisted=True,
                ),
                nullable=True,
            ),
        )

    inspector = sa.inspect(bind)
    index_names = {index["name"] for index in inspector.get_indexes("journals")}
    if "uq_journals_single_opening" not in index_names:
        op.create_index(
            "uq_journals_single_opening",
            "journals",
            ["opening_marker"],
            unique=True,
        )


def downgrade() -> None:
    op.drop_index("uq_journals_single_opening", table_name="journals")
    op.drop_column("journals", "opening_marker")
