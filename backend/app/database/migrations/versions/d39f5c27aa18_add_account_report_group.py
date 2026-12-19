"""Persist report groups and backfill exact Stage 02 aliases."""

from alembic import op
import sqlalchemy as sa

revision = "d39f5c27aa18"
down_revision = "c04d2aa93f71"
branch_labels = None
depends_on = None

# Frozen Stage 02 resolver. Runtime labels, dashboard overrides, and account names
# must not change or participate in the historical backfill.
LEGACY_GROUPS = {
    "ASSET": {
        "ASET_LANCAR": (),
        "ASET_TIDAK_LANCAR": ("Aset Tetap", "Aset Nonlancar", "Aset Non Lancar"),
    },
    "LIABILITY": {
        "LIABILITAS_JANGKA_PENDEK": ("Utang Jangka Pendek", "Liabilitas Lancar"),
        "LIABILITAS_JANGKA_PANJANG": ("Utang Jangka Panjang", "Liabilitas Tidak Lancar"),
    },
    "EQUITY": {
        "MODAL": ("Modal Pemilik",),
        "SALDO_LABA": ("Laba Ditahan",),
        "EKUITAS_LAIN": ("Ekuitas Lainnya", "Prive"),
    },
    "REVENUE": {
        "PENJUALAN_BERSIH": ("Penjualan", "Retur Penjualan", "Potongan Penjualan"),
        "PENGHASILAN_OPERASIONAL_LAIN": (
            "Penghasilan Operasional Lainnya", "Pendapatan Operasional Lain", "Pendapatan Operasional Lainnya",
        ),
        "PENGHASILAN_LAIN": ("Penghasilan Lainnya", "Pendapatan Lain", "Pendapatan Lainnya"),
    },
    "EXPENSE": {
        "HPP": ("Harga Pokok Penjualan", "Beban Pokok Penjualan"),
        "BEBAN_OPERASIONAL": ("Beban Operasi",),
        "BEBAN_KEUANGAN": (),
        "BEBAN_LAIN": ("Beban Lainnya",),
        "BEBAN_PAJAK_PENGHASILAN": (),
    },
}
CHECK_NAME = "ck_accounts_report_group_category"


def _legacy_key(value: str) -> str:
    return "_".join(value.replace("_", " ").upper().split())


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Migrasi Report Group memerlukan akses MySQL daring untuk backfill.")
    db = op.get_bind()
    if db.dialect.name != "mysql" or db.dialect.is_mariadb or db.dialect.server_version_info < (8, 0, 16):
        raise RuntimeError("Migrasi Report Group memerlukan MySQL 8.0.16 atau lebih baru.")

    aliases = {}
    for category, groups in LEGACY_GROUPS.items():
        for group, variants in groups.items():
            for value in (group, *variants):
                key = (category, _legacy_key(value))
                if aliases.setdefault(key, group) != group:
                    raise RuntimeError(f"Alias Report Group legacy ambigu untuk {category}.")

    inspector = sa.inspect(db)
    if "report_group" not in {column["name"] for column in inspector.get_columns("accounts")}:
        pairs = " OR ".join(
            f"(kategori_akun = '{category}' AND report_group IN ({', '.join(map(repr, groups))}))"
            for category, groups in LEGACY_GROUPS.items()
        )
        op.execute(
            "ALTER TABLE accounts "
            "ADD COLUMN report_group VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL, "
            f"ADD CONSTRAINT {CHECK_NAME} CHECK (report_group IS NULL OR "
            f"(LENGTH(report_group) = LENGTH(TRIM(report_group)) AND ({pairs})))"
        )
    elif not any(check["name"] == CHECK_NAME for check in inspector.get_check_constraints("accounts")):
        raise RuntimeError("Kolom report_group sudah ada tanpa constraint yang diharapkan.")

    rows = db.execute(sa.text(
        "SELECT id, kategori_akun, subkategori_akun FROM accounts WHERE report_group IS NULL"
    )).all()
    mapped = []
    for account_id, category, subcategory in rows:
        group = aliases.get((category, _legacy_key(subcategory or "")))
        if group is not None:
            mapped.append({"id": account_id, "group": group})
    if mapped:
        db.execute(sa.text(
            "UPDATE accounts SET report_group = :group, updated_at = updated_at "
            "WHERE id = :id AND report_group IS NULL"
        ), mapped)


def downgrade() -> None:
    raise RuntimeError("Pulihkan backup sebelum migrasi. Menghapus report_group dapat menghilangkan pemetaan akuntan.")
