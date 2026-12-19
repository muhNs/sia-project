"""Authenticated HTTP boundary; database/provider details stay in the service."""

from collections.abc import Callable
from typing import Annotated, TypeVar
from uuid import UUID

from fastapi import Body, Depends, Path, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.middleware.branch_scope import AccountantActor, DbSession
from app.services.ai_agent.schemas import (
    AgentAction, AgentErrorResponse, CreateThreadRequest, ThreadListQuery, UpdateThreadModelRequest,
)
from app.services.ai_agent.service import AIAgentService, AgentServiceError

ThreadId = Annotated[UUID, Path(description="ID sesi AI Agent milik pengguna.")]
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
        body = AgentErrorResponse(detail=exc.detail, code=exc.code, thread_id=exc.thread_id,
                                  issues=exc.issues, snapshot=exc.snapshot)
        return JSONResponse(status_code=exc.status, content=body.model_dump(mode="json", exclude_none=True))


def models(service: AgentService):
    return _respond(service.models)


def create_thread(payload: CreateThreadRequest, service: AgentService):
    return _respond(lambda: service.create(payload))


def list_threads(query: Annotated[ThreadListQuery, Query()], service: AgentService):
    return _respond(lambda: service.list_threads(query))


def get_thread(thread_id: ThreadId, service: AgentService):
    return _respond(lambda: service.get_thread(str(thread_id)))


def actions(thread_id: ThreadId, service: AgentService,
            payload: Annotated[AgentAction | None, Body()] = None,
            retry: Annotated[bool, Query(description="Retry the failed runner task without resubmitting an action.")] = False):
    def execute():
        if retry:
            if payload is None:
                return service.retry(str(thread_id))
        elif payload is not None:
            return service.action(str(thread_id), payload)
        raise AgentServiceError(422, "Kirim satu aksi, atau gunakan retry=true tanpa body.",
                                "invalid_action", thread_id=str(thread_id))
    return _respond(execute)


def update_model(thread_id: ThreadId, payload: UpdateThreadModelRequest, service: AgentService):
    return _respond(lambda: service.update_model(str(thread_id), payload.model_key))
