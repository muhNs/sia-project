"""Rename the sales report group while keeping account identities and timestamps."""

from alembic import op
import sqlalchemy as sa


revision = "94c3e7b28a16"
down_revision = "06bf43e1a2c8"
branch_labels = None
depends_on = None

CHECK_NAME = "ck_accounts_report_group_category"
TRANSITION_CHECK = "ck_accounts_report_group_sales_transition"
OLD_GROUP = "PENJUALAN_BERSIH"
NEW_GROUP = "PENJUALAN"


def _constraint(sales_groups: tuple[str, ...]) -> str:
    groups = {
        "ASSET": ("ASET_LANCAR", "ASET_TIDAK_LANCAR"),
        "LIABILITY": ("LIABILITAS_JANGKA_PENDEK", "LIABILITAS_JANGKA_PANJANG"),
        "EQUITY": ("MODAL", "SALDO_LABA", "EKUITAS_LAIN"),
        "REVENUE": (*sales_groups, "PENGHASILAN_OPERASIONAL_LAIN", "PENGHASILAN_LAIN"),
        "EXPENSE": ("HPP", "BEBAN_OPERASIONAL", "BEBAN_KEUANGAN", "BEBAN_LAIN", "BEBAN_PAJAK_PENGHASILAN"),
    }
    pairs = " OR ".join(
        f"(kategori_akun = '{category}' AND report_group IN ({', '.join(map(repr, values))}))"
        for category, values in groups.items()
    )
    return f"CHECK (report_group IS NULL OR (LENGTH(report_group) = LENGTH(TRIM(report_group)) AND ({pairs})))"


def _rename(source: str, target: str) -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Migrasi Report Group Penjualan memerlukan koneksi MySQL.")
    db = op.get_bind()
    if db.dialect.name != "mysql" or db.dialect.is_mariadb or db.dialect.server_version_info < (8, 0, 16):
        raise RuntimeError("Migrasi Report Group Penjualan memerlukan MySQL 8.0.16 atau lebih baru.")

    checks = {check["name"] for check in sa.inspect(db).get_check_constraints("accounts")}
    active = checks & {CHECK_NAME, TRANSITION_CHECK}
    if active == {CHECK_NAME}:
        op.execute(
            f"ALTER TABLE accounts DROP CHECK {CHECK_NAME}, "
            f"ADD CONSTRAINT {TRANSITION_CHECK} {_constraint((source, target))}"
        )
    elif active != {TRANSITION_CHECK}:
        raise RuntimeError("Constraint Report Group akun berada di luar kondisi migrasi yang diharapkan.")

    # MySQL commits ALTER TABLE implicitly. The transition CHECK also allows a retry after interruption.
    db.execute(sa.text(
        "UPDATE accounts SET report_group = :target, updated_at = updated_at WHERE report_group = :source"
    ), {"source": source, "target": target})
    op.execute(
        f"ALTER TABLE accounts DROP CHECK {TRANSITION_CHECK}, "
        f"ADD CONSTRAINT {CHECK_NAME} {_constraint((target,))}"
    )


def upgrade() -> None:
    _rename(OLD_GROUP, NEW_GROUP)


def downgrade() -> None:
    _rename(NEW_GROUP, OLD_GROUP)
