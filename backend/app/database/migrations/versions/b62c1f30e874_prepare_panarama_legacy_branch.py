"""Prepare the approved Panarama mapping before the multi-branch cutover.

Revision ID: b62c1f30e874
Revises: a18e30c79f42

Keep the legacy keys and nullable scope columns during the rehearsal. The
application must enforce branch scope before this schema can be used for writes.
"""

import json

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.engine import Connection

revision = "b62c1f30e874"
down_revision = "a18e30c79f42"
branch_labels = None
depends_on = None

BRANCH_CODE = "PANARAMA"
BRANCH_NAME = "Panarama"
BRANCH_TABLES = (
    "users",
    "accounts",
    "journals",
    "journal_details",
    "journal_code_sequences",
    "journal_idempotencies",
    "ai_agent_threads",
)
TIMESTAMPED_TABLES = {"users", "accounts", "journals", "ai_agent_threads"}


def _mysql_connection() -> Connection:
    if op.get_context().as_sql:
        raise RuntimeError("Jalankan migrasi Panarama secara online agar data dapat diperiksa.")
    db = op.get_bind()
    if db.dialect.name != "mysql" or db.dialect.is_mariadb:
        raise RuntimeError("Persiapan Panarama memerlukan MySQL.")
    return db


def _require_legacy_rehearsal() -> None:
    if context.get_x_argument(as_dictionary=True).get("stage02_prepare") != "1":
        raise RuntimeError(
            "Pemetaan data lama memerlukan -x stage02_prepare=1 pada salinan database. "
            "Untuk deployment Tahap 01, gunakan revisi a18e30c79f42."
        )


def _legacy_data_exists(db: Connection) -> bool:
    if db.scalar(sa.text("SELECT 1 FROM users WHERE role = 'ACCOUNTANT' LIMIT 1")):
        return True
    return any(
        db.scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1"))
        for table in BRANCH_TABLES if table != "users"
    )


def _validate_legacy_data(db: Connection) -> None:
    active_admins = db.scalar(sa.text("SELECT COUNT(*) FROM users WHERE admin_marker = 1 AND status = 1"))
    if active_admins != 1:
        raise RuntimeError("Persiapan Panarama memerlukan satu ADMIN aktif dari Tahap 01.")

    orphan = db.scalar(sa.text(
        "SELECT d.id FROM journal_details d "
        "LEFT JOIN journals j ON j.id = d.journal_id "
        "LEFT JOIN accounts a ON a.kode_akun = d.kode_akun "
        "WHERE j.id IS NULL OR a.kode_akun IS NULL LIMIT 1"
    ))
    if orphan is not None:
        raise RuntimeError(f"Detail jurnal {orphan} tidak memiliki pasangan akun atau jurnal.")

    bad_journal = db.scalar(sa.text(
        "SELECT j.id FROM journals j LEFT JOIN journal_details d ON d.journal_id = j.id "
        "GROUP BY j.id HAVING COUNT(d.id) < 2 OR SUM(d.debit) <> SUM(d.kredit) LIMIT 1"
    ))
    if bad_journal is not None:
        raise RuntimeError(f"Jurnal {bad_journal} tidak seimbang atau memiliki kurang dari dua baris.")

    existing_journals = set(db.scalars(sa.text("SELECT id FROM journals")))
    for rec_id, response in db.execute(sa.text("SELECT id, response_json FROM journal_idempotencies")):
        try:
            journal_ids = json.loads(response)["journalIds"]
        except (TypeError, ValueError, KeyError):
            journal_ids = None
        valid_ids = isinstance(journal_ids, list) and journal_ids and all(
            type(journal_id) is int and journal_id in existing_journals for journal_id in journal_ids
        )
        if not valid_ids:
            raise RuntimeError(f"Replay idempotensi {rec_id} tidak dapat dipetakan ke jurnal lama.")


def _existing_branch_id(db: Connection) -> int | None:
    if not sa.inspect(db).has_table("branches"):
        return None
    rows = db.execute(sa.text("SELECT id, code, name, status FROM branches LIMIT 2")).all()
    if not rows:
        return None
    if len(rows) != 1 or tuple(rows[0][1:]) != (BRANCH_CODE, BRANCH_NAME, 1):
        raise RuntimeError("Data cabang yang ada tidak cocok dengan pemetaan tunggal Panarama.")
    return rows[0].id


def _create_branch_table() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("status", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("accounting_config", sa.JSON(none_as_null=True)),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column(
            "updated_at", sa.TIMESTAMP(), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("code", name=op.f("uq_branches_code")),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def _columns(db: Connection, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(db).get_columns(table)}


def _prepare_columns(db: Connection) -> None:
    for table in BRANCH_TABLES:
        if "branch_id" not in _columns(db, table):
            # Add the column, its index and its FK together so an interrupted run can resume.
            op.execute(
                f"ALTER TABLE {table} ADD COLUMN branch_id BIGINT NULL, "
                f"ADD INDEX ix_{table}_branch_id (branch_id), "
                f"ADD CONSTRAINT fk_{table}_branch_id_branches "
                "FOREIGN KEY (branch_id) REFERENCES branches (id) ON DELETE RESTRICT"
            )
    if "id" not in _columns(db, "accounts"):
        op.execute(
            "ALTER TABLE accounts ADD COLUMN id BIGINT NOT NULL AUTO_INCREMENT, "
            "ADD UNIQUE INDEX uq_accounts_id (id)"
        )
    if "account_id" not in _columns(db, "journal_details"):
        op.add_column("journal_details", sa.Column("account_id", sa.BigInteger()))


def _backfill(db: Connection, branch_id: int) -> None:
    params = {"branch_id": branch_id}
    for table in BRANCH_TABLES:
        assigned_elsewhere = db.scalar(sa.text(
            f"SELECT 1 FROM {table} "
            "WHERE branch_id IS NOT NULL AND branch_id <> :branch_id LIMIT 1"
        ), params)
        if assigned_elsewhere:
            raise RuntimeError(f"Ada data {table} yang sudah ditetapkan ke cabang lain.")
    if db.scalar(sa.text(
        "SELECT 1 FROM users WHERE role = 'ADMIN' AND branch_id IS NOT NULL LIMIT 1"
    )):
        raise RuntimeError("ADMIN harus tetap tanpa cabang.")

    for table in BRANCH_TABLES:
        if table == "journal_details":
            continue
        keep_timestamp = ", updated_at = updated_at" if table in TIMESTAMPED_TABLES else ""
        accountants_only = " AND role = 'ACCOUNTANT'" if table == "users" else ""
        db.execute(sa.text(
            f"UPDATE {table} SET branch_id = :branch_id{keep_timestamp} "
            f"WHERE branch_id IS NULL{accountants_only}"
        ), params)

    db.execute(sa.text(
        "UPDATE journal_details d "
        "JOIN journals j ON j.id = d.journal_id "
        "JOIN accounts a ON a.kode_akun = d.kode_akun AND a.branch_id = j.branch_id "
        "SET d.branch_id = j.branch_id, d.account_id = a.id "
        "WHERE d.branch_id IS NULL OR d.account_id IS NULL"
    ))
    for table in BRANCH_TABLES:
        accountants_only = " AND role = 'ACCOUNTANT'" if table == "users" else ""
        if db.scalar(sa.text(
            f"SELECT 1 FROM {table} WHERE branch_id IS NULL{accountants_only} LIMIT 1"
        )):
            raise RuntimeError(f"Backfill cabang belum lengkap pada {table}.")

    mismatch = db.scalar(sa.text(
        "SELECT d.id FROM journal_details d JOIN journals j ON j.id = d.journal_id "
        "LEFT JOIN accounts a ON a.id = d.account_id AND a.branch_id = d.branch_id "
        "AND a.kode_akun = d.kode_akun "
        "WHERE a.id IS NULL OR d.branch_id <> j.branch_id LIMIT 1"
    ))
    if mismatch is not None:
        raise RuntimeError(f"Backfill akun dan cabang tidak cocok pada detail jurnal {mismatch}.")


def _protect_detail_links(db: Connection) -> None:
    for table, parent_id in (("journals", "journal_id"), ("accounts", "account_id")):
        index = f"uq_{table}_branch_id_id"
        if index not in {item["name"] for item in sa.inspect(db).get_indexes(table)}:
            op.create_index(index, table, ["branch_id", "id"], unique=True)
        fk = f"fk_journal_details_branch_id_{table}"
        if fk not in {item["name"] for item in sa.inspect(db).get_foreign_keys("journal_details")}:
            op.create_foreign_key(
                fk, "journal_details", table, ["branch_id", parent_id], ["branch_id", "id"],
                ondelete="RESTRICT",
            )


def upgrade() -> None:
    db = _mysql_connection()
    has_legacy_data = _legacy_data_exists(db)
    if has_legacy_data:
        _require_legacy_rehearsal()
        _validate_legacy_data(db)
    branch_id = _existing_branch_id(db)
    if not sa.inspect(db).has_table("branches"):
        _create_branch_table()
    _prepare_columns(db)
    if has_legacy_data:
        if branch_id is None:
            result = db.execute(sa.text(
                "INSERT INTO branches (code, name) VALUES (:code, :name)"
            ), {"code": BRANCH_CODE, "name": BRANCH_NAME})
            branch_id = result.lastrowid
        _backfill(db, branch_id)
    _protect_detail_links(db)


def downgrade() -> None:
    db = _mysql_connection()
    if _existing_branch_id(db) is not None:
        _require_legacy_rehearsal()
    for table in ("journals", "accounts"):
        op.drop_constraint(f"fk_journal_details_branch_id_{table}", "journal_details", type_="foreignkey")
        op.drop_index(f"uq_{table}_branch_id_id", table_name=table)
    op.drop_column("journal_details", "account_id")
    # Dropping the standalone auto-increment column also removes its unique index.
    op.drop_column("accounts", "id")
    for table in reversed(BRANCH_TABLES):
        op.execute(
            f"ALTER TABLE {table} DROP FOREIGN KEY fk_{table}_branch_id_branches, "
            f"DROP INDEX ix_{table}_branch_id, DROP COLUMN branch_id"
        )
    op.drop_table("branches")
