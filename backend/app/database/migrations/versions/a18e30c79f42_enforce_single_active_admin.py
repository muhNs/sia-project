"""Enforce a single active administrator.

Revision ID: a18e30c79f42
Revises: f7b5d3a10c24
"""

from alembic import op
import sqlalchemy as sa

revision = "a18e30c79f42"
down_revision = "f7b5d3a10c24"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Jalankan migrasi online untuk memeriksa administrator sebelum DDL.")
    db = op.get_bind()
    if (
        db.dialect.name != "mysql"
        or db.dialect.is_mariadb
        or db.dialect.server_version_info < (8, 0, 16)
    ):
        raise RuntimeError("Migrasi administrator memerlukan MySQL 8.0.16 atau lebih baru.")
    total, inactive = db.execute(
        sa.text(
            "SELECT COUNT(*), COUNT(CASE WHEN status <> 1 THEN 1 END) "
            "FROM users WHERE role = 'ADMIN'"
        )
    ).one()
    if total > 1 or inactive:
        raise RuntimeError(
            f"Migrasi dihentikan: ditemukan {total} akun ADMIN, termasuk {inactive} nonaktif. "
            "Pemilik sistem harus menyelesaikan konflik administrator sebelum mengulang migrasi."
        )

    # Apply all three changes in one InnoDB ALTER TABLE.
    op.execute(
        "ALTER TABLE users "
        "ADD COLUMN admin_marker INTEGER "
        "GENERATED ALWAYS AS (CASE WHEN role = 'ADMIN' THEN 1 ELSE NULL END) STORED, "
        "ADD UNIQUE INDEX uq_users_single_admin (admin_marker), "
        "ADD CONSTRAINT ck_users_admin_active CHECK (role <> 'ADMIN' OR status = 1)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE users "
        "DROP CHECK ck_users_admin_active, "
        "DROP INDEX uq_users_single_admin, "
        "DROP COLUMN admin_marker"
    )
