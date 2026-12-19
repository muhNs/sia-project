"""Terima input yang telah divalidasi, panggil service, dan bentuk respons HTTP."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import File, HTTPException, Path, Query, Response, UploadFile, status

from app.core.report_groups import REPORT_GROUPS
from app.middleware.branch_scope import AccountantActor, CurrentUser, DbSession, SingleBranch, resolve_branch
from app.services.coa import importer, service
from app.database.models.enums import AccountCategory, AccountStatus
from app.services.coa.schemas import (
    AccountInput,
    AccountImportResponse,
    AccountListQuery,
    AccountOptionResponse,
    AccountPage,
    AccountResponse,
    AccountUpdate,
    ReportGroupOption,
)

KodeAkunPath = Annotated[str, Path(min_length=1, max_length=20)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.AccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.AccountConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.AccountValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def create_account(payload: AccountInput, db: DbSession, actor: AccountantActor) -> AccountResponse:
    with _http_errors():
        account = service.create_account(db, payload, actor)
    return AccountResponse.model_validate(account)


async def import_accounts(
    db: DbSession,
    response: Response,
    actor: AccountantActor,
    file: Annotated[UploadFile | None, File()] = None,
) -> AccountImportResponse:
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=[{"row": None, "field": "file", "message": "File wajib diunggah."}],
        )
    try:
        result = importer.import_accounts(db, file.filename or "", await file.read(), actor)
    except importer.AccountImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.errors) from exc
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result


def get_account_options(
    db: DbSession,
    branch: SingleBranch,
    status_filter: Annotated[AccountStatus, Query(alias="status")] = AccountStatus.ACTIVE,
) -> list[AccountOptionResponse]:
    accounts = service.get_account_options(db, branch, status_filter)
    return [AccountOptionResponse.from_account(account) for account in accounts]


def get_all_account(query: Annotated[AccountListQuery, Query()], db: DbSession, actor: CurrentUser) -> AccountPage:
    scope = resolve_branch(db, actor, query.branch_id, allow_all=True)
    accounts, total = service.get_all_account(db, query, scope)
    return AccountPage(
        items=[AccountResponse.model_validate(account) for account in accounts],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


def get_report_groups(kategori_akun: AccountCategory | None = None) -> list[ReportGroupOption]:
    return [
        ReportGroupOption(value=value, label=label, kategori_akun=category)
        for category, groups in REPORT_GROUPS.items()
        if kategori_akun is None or kategori_akun == category
        for value, label in groups.items()
    ]


def get_account_by_id(kode_akun: KodeAkunPath, db: DbSession, branch: SingleBranch) -> AccountResponse:
    with _http_errors():
        account = service.get_account_by_id(db, kode_akun, branch)
    return AccountResponse.model_validate(account)


def update_account(
    kode_akun: KodeAkunPath, payload: AccountUpdate, db: DbSession, actor: AccountantActor,
) -> AccountResponse:
    with _http_errors():
        account = service.update_account(db, kode_akun, payload, actor)
    return AccountResponse.model_validate(account)


def delete_account(kode_akun: KodeAkunPath, db: DbSession, actor: AccountantActor) -> None:
    with _http_errors():
        service.delete_account(db, kode_akun, actor)
