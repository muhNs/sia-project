"""Activate branch keys after the legacy mapping has been verified."""

import json

from alembic import context, op
import sqlalchemy as sa

from app.core.config import get_settings

revision = "c04d2aa93f71"
down_revision = "b62c1f30e874"
branch_labels = None
depends_on = None

ACCOUNTING_TABLES = (
    "accounts", "journals", "journal_details", "journal_code_sequences",
    "journal_idempotencies", "ai_agent_threads",
)


def _preflight(db) -> None:
    for table in ACCOUNTING_TABLES:
        if db.scalar(sa.text(f"SELECT 1 FROM {table} WHERE branch_id IS NULL LIMIT 1")):
            raise RuntimeError(f"Ada data tanpa cabang pada {table}; perbaiki backfill sebelum cutover.")
    if db.scalar(sa.text(
        "SELECT 1 FROM users WHERE (role = 'ACCOUNTANT' AND branch_id IS NULL) "
        "OR (role = 'ADMIN' AND branch_id IS NOT NULL) LIMIT 1"
    )):
        raise RuntimeError("Penugasan pengguna belum memenuhi kebijakan cabang.")
    if db.scalar(sa.text("SELECT 1 FROM journal_details WHERE account_id IS NULL LIMIT 1")):
        raise RuntimeError("Ada detail jurnal tanpa identitas akun baru.")

    rehearsal = context.get_x_argument(as_dictionary=True).get("stage02_rehearsal") == "1"
    unmanageable = db.scalars(sa.text(
        "SELECT j.id FROM journals j JOIN users u ON u.id = j.created_by "
        "WHERE j.status = 'DRAFT' AND j.jenis_jurnal = 'GENERAL' "
        "AND (u.role = 'ADMIN' OR u.status <> 1) ORDER BY j.id LIMIT 20"
    )).all()
    if unmanageable and not rehearsal:
        raise RuntimeError(
            f"Keputusan pemilik sistem diperlukan untuk draft jurnal {unmanageable} sebelum cutover."
        )


def _copy_legacy_config(db) -> None:
    branch_id = db.scalar(sa.text(
        "SELECT id FROM branches WHERE code = 'PANARAMA' AND accounting_config IS NULL"
    ))
    if branch_id is None:
        return
    settings = get_settings()
    categories = dict(db.execute(sa.text(
        "SELECT kode_akun, kategori_akun FROM accounts WHERE branch_id = :branch"
    ), {"branch": branch_id}).tuples().all())
    config = {
        "journal_cash_bank_account_codes": settings.journal_cash_bank_account_codes,
        "dashboard_cash_account_codes": settings.dashboard_cash_account_codes,
        "dashboard_coverage_start": (
            settings.dashboard_coverage_start.isoformat() if settings.dashboard_coverage_start else None
        ),
        "dashboard_account_groups": {
            code: group.model_dump(mode="json") for code, group in settings.dashboard_account_groups.items()
        },
    }
    cash_codes = set(config["journal_cash_bank_account_codes"]) | set(config["dashboard_cash_account_codes"])
    invalid = sorted(code for code in cash_codes if categories.get(code) != "ASSET")
    invalid.extend(
        code for code, group in config["dashboard_account_groups"].items()
        if categories.get(code) != group["category"]
    )
    if invalid:
        raise RuntimeError(f"Konfigurasi akun legacy Panarama perlu ditinjau untuk kode {sorted(set(invalid))}.")
    db.execute(sa.text("UPDATE branches SET accounting_config = :config WHERE id = :branch"), {
        "config": json.dumps(config), "branch": branch_id,
    })


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Migrasi cabang memerlukan preflight online.")
    db = op.get_bind()
    _preflight(db)
    _copy_legacy_config(db)

    op.execute(
        "ALTER TABLE journal_details DROP FOREIGN KEY fk_journal_details_kode_akun_accounts, "
        "DROP FOREIGN KEY fk_journal_details_journal_id_journals, "
        "DROP COLUMN kode_akun, MODIFY account_id BIGINT NOT NULL"
    )
    op.execute(
        "ALTER TABLE accounts DROP PRIMARY KEY, ADD PRIMARY KEY (id), DROP INDEX uq_accounts_id, "
        "ADD UNIQUE INDEX uq_accounts_branch_id_kode_akun (branch_id, kode_akun)"
    )
    op.execute(
        "ALTER TABLE journals DROP INDEX uq_journals_nomor_jurnal, "
        "DROP INDEX uq_journals_single_opening, "
        "ADD UNIQUE INDEX uq_journals_branch_id_nomor_jurnal (branch_id, nomor_jurnal), "
        "ADD UNIQUE INDEX uq_journals_branch_id_opening_marker (branch_id, opening_marker)"
    )
    op.execute(
        "ALTER TABLE journal_code_sequences DROP INDEX uq_journal_code_sequences_date_type, "
        "ADD UNIQUE INDEX uq_journal_code_sequences_branch_date_type "
        "(branch_id, tanggal_pembuatan, tipe_kode)"
    )
    op.create_index("ix_journal_idempotencies_user_id", "journal_idempotencies", ["user_id"])
    op.execute(
        "ALTER TABLE journal_idempotencies DROP INDEX uq_journal_idempotencies_user_operation_key, "
        "ADD UNIQUE INDEX uq_journal_idempotencies_branch_user_operation_key "
        "(branch_id, user_id, operation, idempotency_key)"
    )
    op.execute(
        "ALTER TABLE ai_agent_threads "
        "ADD INDEX ix_ai_agent_threads_branch_user_updated (branch_id, user_id, updated_at)"
    )
    # Keep the old leading user_id index because it supports the ownership FK.
    for table in ACCOUNTING_TABLES:
        op.execute(f"ALTER TABLE {table} MODIFY branch_id BIGINT NOT NULL")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_role_branch CHECK ("
        "(role = 'ADMIN' AND branch_id IS NULL) OR (role = 'ACCOUNTANT' AND branch_id IS NOT NULL))"
    )
    op.execute(
        "UPDATE auth_sessions s JOIN users u ON u.id = s.user_id "
        "SET s.revoked_at = UTC_TIMESTAMP() WHERE u.role = 'ACCOUNTANT' AND s.revoked_at IS NULL"
    )


def downgrade() -> None:
    raise RuntimeError(
        "Pulihkan backup sebelum cutover. Skema lama memakai kode akun dan nomor jurnal unik global."
    )
