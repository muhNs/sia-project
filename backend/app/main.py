from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.api import router as routes_v1_router
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

_CREDENTIAL_REQUEST_FIELDS = {
    "login": {"email", "password"},
    "create_user": {"name", "email", "password", "role", "branchId"},
    "reset_password": {"adminPassword", "newPassword", "confirmPassword"},
}
_SAFE_CREDENTIAL_MESSAGES = {
    "missing": "Field wajib diisi.",
    "too_short": "Field terlalu pendek.",
    "too_long": "Field terlalu panjang.",
    "json_invalid": "Format JSON tidak valid.",
    "extra_forbidden": "Field tambahan tidak diizinkan.",
    "password_mismatch": "Konfirmasi password baru tidak cocok.",
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Requested-With", "Idempotency-Key"],
    expose_headers=["Retry-After", "X-Accounting-Config-Impact"],
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    errors: list[dict[str, object]] = []
    fields = _CREDENTIAL_REQUEST_FIELDS.get(getattr(request.scope.get("route"), "name", ""))
    for error in exc.errors():
        location = error.get("loc", ())
        if fields is not None:
            # Parser details, extra field names and arbitrary inputs may echo credentials.
            safe_location = ["body"]
            if len(location) == 2 and location[0] == "body" and location[1] in fields:
                safe_location.append(location[1])
            elif location == ("path", "user_id"):
                safe_location = ["path", "user_id"]
            error_type = error["type"]
            sanitized = {
                "loc": safe_location,
                "type": error_type,
                "msg": _SAFE_CREDENTIAL_MESSAGES.get(error_type, "Nilai tidak valid."),
            }
        else:
            sanitized = dict(error)
            if any("password" in str(part).lower() for part in location):
                sanitized.pop("input", None)
        errors.append(sanitized)
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(errors)},
    )


app.include_router(routes_v1_router)
