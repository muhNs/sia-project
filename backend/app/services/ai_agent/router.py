"""Six stage 3 endpoints under /api/v1/ai-agent."""

from fastapi import APIRouter, Depends

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.ai_agent import controller
from app.services.ai_agent.schemas import (
    AgentErrorResponse, ModelCatalogResponse, ThreadModelResponse, ThreadPage, ThreadSnapshot,
)
from app.services.ai_agent.streaming import MEDIA_TYPE

router = APIRouter(prefix="/ai-agent", tags=["AI Agent"], dependencies=[Depends(require_roles(UserRole.ACCOUNTANT))], responses={
    code: {"model": AgentErrorResponse} for code in (401, 403, 404, 409, 422, 503, 504)
})

router.add_api_route("/models", controller.models, methods=["GET"], response_model=ModelCatalogResponse)
event_stream = {"content": {MEDIA_TYPE: {"schema": {"type": "string"}}}}
router.add_api_route("/threads", controller.create_thread, methods=["POST"], status_code=201,
                     response_model=ThreadSnapshot, responses={201: event_stream})
router.add_api_route("/threads", controller.list_threads, methods=["GET"], response_model=ThreadPage)
router.add_api_route("/threads/{thread_id}", controller.get_thread, methods=["GET"], response_model=ThreadSnapshot)
router.add_api_route("/threads/{thread_id}/actions", controller.actions, methods=["POST"],
                     response_model=ThreadSnapshot, responses={200: event_stream})
router.add_api_route("/threads/{thread_id}/model", controller.update_model, methods=["PATCH"], response_model=ThreadModelResponse)
