"""SSE transport for a single synchronous AI Agent operation."""

import asyncio
from collections.abc import AsyncIterator, Callable
import json
import logging
from typing import Any

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.services.ai_agent.schemas import AgentErrorResponse, ThreadSnapshot
from app.services.ai_agent.service import AgentEventSink, AgentServiceError

MEDIA_TYPE = "text/event-stream"
AgentRun = Callable[[AgentEventSink | None], ThreadSnapshot]
logger = logging.getLogger(__name__)


def accepts_sse(accept: str | None) -> bool:
    for entry in (accept or "").split(","):
        media_type, *parameters = entry.lower().split(";")
        if media_type.strip() != MEDIA_TYPE:
            continue
        options = dict(parameter.strip().split("=", 1) for parameter in parameters if "=" in parameter)
        try:
            if 0 < float(options.get("q", "1")) <= 1:
                return True
        except ValueError:
            continue
    return False


def error_body(exc: AgentServiceError) -> dict[str, Any]:
    return AgentErrorResponse(
        detail=exc.detail, code=exc.code, thread_id=exc.thread_id,
        issues=exc.issues, snapshot=exc.snapshot,
    ).model_dump(mode="json", exclude_none=True)


def stream_run(operation: AgentRun, *, status_code: int = 200) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        listening = True

        def emit(kind: str, data: dict[str, Any]) -> None:
            if listening:
                try:
                    loop.call_soon_threadsafe(queue.put_nowait, (kind, data))
                except RuntimeError:
                    if not loop.is_closed():
                        raise

        def run() -> None:
            try:
                snapshot = operation(emit).model_dump(mode="json")
            except AgentServiceError as exc:
                emit("error", {**error_body(exc), "status": exc.status})
            except HTTPException as exc:
                emit("error", {"status": exc.status_code, "code": "http_error", "detail": exc.detail})
            except Exception as exc:
                logger.error("AI stream operation failed (%s)", type(exc).__name__)
                emit("error", {"status": 500, "code": "internal_error", "detail": "Proses AI Agen gagal."})
            else:
                emit("snapshot", snapshot)

        # A disconnected reader must not cancel or replay an already-started action.
        worker = loop.run_in_executor(None, run)
        try:
            while True:
                try:
                    kind, data = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                if kind in {"snapshot", "error"}:
                    await worker
                    return
        finally:
            listening = False

    return StreamingResponse(events(), media_type=MEDIA_TYPE, status_code=status_code, headers={
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "Vary": "Accept",
    })
