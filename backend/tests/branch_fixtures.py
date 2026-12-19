"""Use the current ORM schema for SQLite fixtures and a default test branch."""

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database import model_registry  # noqa: F401
from app.database.base import Base
from app.database.models.account import Account
from app.database.models.branch import Branch


def create_sqlite_schema(engine, *models, accounting_config=None) -> None:
    tables = [Branch.__table__, *(model.__table__ for model in models)] if models else Base.metadata.sorted_tables
    with engine.begin() as connection:
        for table in tables:
            ddl = str(CreateTable(table).compile(dialect=connection.dialect))
            connection.exec_driver_sql(
                ddl.replace("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "CURRENT_TIMESTAMP")
            )
            for index in table.indexes:
                connection.execute(CreateIndex(index))
    with Session(engine) as db:
        db.add(Branch(id=1, code="TEST", name="Test Branch", accounting_config=accounting_config))
        db.commit()


def account_by_code(db: Session, code: str, branch_id: int = 1) -> Account | None:
    return db.scalar(select(Account).where(Account.branch_id == branch_id, Account.kode_akun == code))


def account_id(db: Session, code: str) -> int:
    account = account_by_code(db, code)
    return account.id if account is not None else 999999  # Orphan fixture for report validation.
