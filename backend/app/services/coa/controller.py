"""Terima input yang telah divalidasi, panggil service, dan bentuk respons HTTP."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, File, HTTPException, Path, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.coa import importer, service
from app.database.models.enums import AccountStatus
from app.services.coa.schemas import (
    AccountInput,
    AccountImportResponse,
    AccountListQuery,
    AccountOptionResponse,
    AccountPage,
    AccountResponse,
)

DbSession = Annotated[Session, Depends(get_db)]
KodeAkunPath = Annotated[str, Path(min_length=1, max_length=20)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.AccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.AccountConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


def create_account(payload: AccountInput, db: DbSession) -> AccountResponse:
    with _http_errors():
        account = service.create_account(db, payload)
    return AccountResponse.model_validate(account)


async def import_accounts(
    db: DbSession,
    response: Response,
    file: Annotated[UploadFile | None, File()] = None,
) -> AccountImportResponse:
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=[{"row": None, "field": "file", "message": "File wajib diunggah."}],
        )
    try:
        result = importer.import_accounts(db, file.filename or "", await file.read())
    except importer.AccountImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.errors) from exc
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result


def get_account_options(
    db: DbSession,
    status_filter: Annotated[AccountStatus, Query(alias="status")] = AccountStatus.ACTIVE,
) -> list[AccountOptionResponse]:
    query = AccountListQuery(status=status_filter, page=1, page_size=100)
    accounts, _ = service.get_all_account(db, query)
    return [AccountOptionResponse.from_account(account) for account in accounts]


def get_all_account(query: Annotated[AccountListQuery, Query()], db: DbSession) -> AccountPage:
    accounts, total = service.get_all_account(db, query)
    return AccountPage(
        items=[AccountResponse.model_validate(account) for account in accounts],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


def get_account_by_id(kode_akun: KodeAkunPath, db: DbSession) -> AccountResponse:
    with _http_errors():
        account = service.get_account_by_id(db, kode_akun)
    return AccountResponse.model_validate(account)


def update_account(
    kode_akun: KodeAkunPath, payload: AccountInput, db: DbSession
) -> AccountResponse:
    with _http_errors():
        account = service.update_account(db, kode_akun, payload)
    return AccountResponse.model_validate(account)


def delete_account(kode_akun: KodeAkunPath, db: DbSession) -> None:
    with _http_errors():
        service.delete_account(db, kode_akun)
