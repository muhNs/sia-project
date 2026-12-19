import logging
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.middleware.branch_scope import AccountantActor, CurrentUser, DbSession
from app.services.journal_references import service
from app.services.journal_references.importer import MAX_UPLOAD, ImportFileError
from app.services.journal_references.schemas import ImportOptions, ImportPreview, ImportResult, ReferenceDetail, ReferencePage, ReferenceQuery, StatusUpdate

router = APIRouter(prefix="/journal-references", tags=["Journal references"])
logger = logging.getLogger(f"uvicorn.error.{__name__}")
ReferenceId = Annotated[int, Path(ge=1, le=2**63 - 1)]
_MAX_MULTIPART = MAX_UPLOAD + 32 * 1024
_UPLOAD_FIELDS = {
    "file": {"type": "string", "format": "binary"},
    "options": {"type": "string", "description": "JSON ImportOptions"},
    "expectedFingerprint": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
}


def _upload_schema(*required: str) -> dict:
    fields = _UPLOAD_FIELDS if "expectedFingerprint" in required else {
        name: value for name, value in _UPLOAD_FIELDS.items() if name != "expectedFingerprint"
    }
    return {"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "properties": fields, "required": list(required)},
    }}}}


async def _upload(request: Request, *, commit: bool = False) -> tuple[str, bytes, ImportOptions, str | None]:
    # The authenticated route dependency runs before reading any part of the upload.
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(422, "Gunakan multipart/form-data.")
    length = request.headers.get("content-length")
    if length is not None and length.isdecimal() and len(length) <= 12 and int(length) > _MAX_MULTIPART:
        raise HTTPException(413, "Ukuran upload melebihi batas 5 MB.")

    async def bounded_stream():
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > _MAX_MULTIPART:
                raise HTTPException(413, "Ukuran upload melebihi batas 5 MB.")
            yield chunk

    try:
        form = await MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=2,
                                     max_part_size=8192).parse()
    except MultiPartException as exc:
        raise HTTPException(422, "Struktur upload multipart tidak valid.") from exc
    try:
        allowed = {"file", "options", "expectedFingerprint"} if commit else {"file", "options"}
        if len(form.multi_items()) != len(form) or set(form) - allowed:
            raise HTTPException(422, "Field upload tidak valid atau berulang.")
        file = form.get("file")
        if not isinstance(file, UploadFile) or not file.filename:
            raise HTTPException(422, "File jurnal wajib diunggah.")
        raw_options = form.get("options", "{}")
        if not isinstance(raw_options, str):
            raise HTTPException(422, "Opsi impor harus berupa JSON.")
        try:
            options = ImportOptions.model_validate_json(raw_options)
        except ValidationError as exc:
            raise HTTPException(422, "Opsi impor atau mapping kolom tidak valid.") from exc
        fingerprint = form.get("expectedFingerprint")
        if commit and (not isinstance(fingerprint, str) or re.fullmatch(r"[a-f0-9]{64}", fingerprint) is None):
            raise HTTPException(422, "expectedFingerprint dari preview final wajib diisi.")
        body = await file.read(MAX_UPLOAD + 1)
        if len(body) > MAX_UPLOAD:
            raise HTTPException(413, "Ukuran file melebihi 5 MB.")
        return file.filename, body, options, fingerprint
    finally:
        await form.close()


def _file_error(exc: ImportFileError, actor: AccountantActor) -> HTTPException:
    logger.info("journal_reference.upload actor_id=%s branch_id=%s status=%s field=%s",
                actor.id, actor.branch_id, exc.status, exc.issue.field)
    return HTTPException(exc.status, detail=[exc.issue.model_dump(mode="json", by_alias=True)])


def _release_auth_read(db: DbSession, actor: AccountantActor) -> None:
    if actor in db:
        db.expunge(actor)
    db.rollback()


@router.post("/preview", openapi_extra=_upload_schema("file"))
async def preview(request: Request, db: DbSession, actor: AccountantActor) -> ImportPreview:
    await run_in_threadpool(_release_auth_read, db, actor)
    filename, content, options, _ = await _upload(request)
    try:
        return await run_in_threadpool(service.preview_import, db, actor, filename, content, options)
    except ImportFileError as exc:
        raise _file_error(exc, actor) from exc


@router.post("/import", openapi_extra=_upload_schema("file", "options", "expectedFingerprint"), status_code=201)
async def import_file(request: Request, response: Response, db: DbSession, actor: AccountantActor) -> ImportResult:
    await run_in_threadpool(_release_auth_read, db, actor)
    filename, content, options, fingerprint = await _upload(request, commit=True)
    try:
        result = await run_in_threadpool(service.commit_import, db, actor, filename, content, options, fingerprint)
    except ImportFileError as exc:
        raise _file_error(exc, actor) from exc
    if not result.inserted:
        response.status_code = 200
    return result


@router.get("")
def list_references(query: Annotated[ReferenceQuery, Query()], db: DbSession, actor: CurrentUser) -> ReferencePage:
    return service.list_references(db, actor, query)


@router.get("/{reference_id}")
def get_reference(reference_id: ReferenceId, db: DbSession, actor: AccountantActor) -> ReferenceDetail:
    return service.get_reference(db, actor, reference_id)


@router.patch("/{reference_id}/status")
def change_status(reference_id: ReferenceId, payload: StatusUpdate, db: DbSession,
                  actor: AccountantActor) -> ReferenceDetail:
    return service.change_status(db, actor, reference_id, payload)
