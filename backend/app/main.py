from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.api import router as routes_v1_router
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Requested-With", "Idempotency-Key"],
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    errors: list[dict[str, object]] = []
    for error in exc.errors():
        sanitized = dict(error)
        if request.url.path == "/api/v1/auth/login" or any(
            "password" in str(part).lower() for part in error.get("loc", ())
        ):
            sanitized.pop("input", None)
        errors.append(sanitized)
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(errors)},
    )


app.include_router(routes_v1_router)
