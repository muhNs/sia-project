"""Authenticated HTTP boundary; database/provider details stay in the service."""

from collections.abc import Callable
from typing import Annotated, TypeVar
from uuid import UUID

from fastapi import Body, Depends, Header, Path, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.middleware.branch_scope import AccountantActor, DbSession
from app.services.ai_agent.schemas import (
    AgentAction, CreateThreadRequest, ThreadListQuery, ThreadSnapshot, UpdateThreadModelRequest,
)
from app.services.ai_agent.service import AIAgentService, AgentEventSink, AgentServiceError
from app.services.ai_agent.streaming import AgentRun, accepts_sse, error_body, stream_run

ThreadId = Annotated[UUID, Path(description="ID sesi AI Agent milik pengguna.")]
Accept = Annotated[str | None, Header()]
T = TypeVar("T")


def get_ai_agent_service(db: DbSession, actor: AccountantActor,
                         settings: Annotated[Settings, Depends(get_settings)]) -> AIAgentService:
    user_id = actor.id
    branch_id = actor.branch_id
    session_id = db.info.get("authenticated_session_id")
    engine = db.get_bind()
    # Authentication opened a read transaction. Release it before waiting on an LLM.
    db.rollback()
    def session_factory() -> Session:
        return Session(engine, autoflush=False, expire_on_commit=False,
                       info={"authenticated_session_id": session_id})

    return AIAgentService(session_factory, user_id, branch_id, settings)


AgentService = Annotated[AIAgentService, Depends(get_ai_agent_service)]


def _respond(operation: Callable[[], T]) -> T | JSONResponse:
    try:
        return operation()
    except AgentServiceError as exc:
        return JSONResponse(status_code=exc.status, content=error_body(exc))


def _run_response(
    operation: AgentRun, accept: str | None, *, status_code: int = 200,
) -> ThreadSnapshot | JSONResponse | StreamingResponse:
    if accepts_sse(accept):
        return stream_run(operation, status_code=status_code)
    return _respond(lambda: operation(None))


def models(service: AgentService):
    return _respond(service.models)


def create_thread(payload: CreateThreadRequest, service: AgentService, accept: Accept = None):
    return _run_response(lambda emit: service.create(payload, emit=emit), accept, status_code=201)


def list_threads(query: Annotated[ThreadListQuery, Query()], service: AgentService):
    return _respond(lambda: service.list_threads(query))


def get_thread(thread_id: ThreadId, service: AgentService):
    return _respond(lambda: service.get_thread(str(thread_id)))


def actions(thread_id: ThreadId, service: AgentService,
            payload: Annotated[AgentAction | None, Body()] = None,
            retry: Annotated[bool, Query(description="Retry the failed runner task without resubmitting an action.")] = False,
            accept: Accept = None):
    def execute(emit: AgentEventSink | None) -> ThreadSnapshot:
        if retry:
            return service.retry(str(thread_id), emit=emit)
        assert payload is not None
        return service.action(str(thread_id), payload, emit=emit)

    if retry == (payload is not None):
        exc = AgentServiceError(422, "Kirim satu aksi, atau gunakan retry=true tanpa body.",
                                "invalid_action", thread_id=str(thread_id))
        return JSONResponse(status_code=exc.status, content=error_body(exc))
    return _run_response(execute, accept)


def update_model(thread_id: ThreadId, payload: UpdateThreadModelRequest, service: AgentService):
    return _respond(lambda: service.update_model(str(thread_id), payload.model_key))
