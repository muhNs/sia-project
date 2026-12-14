from fastapi import APIRouter, Response, status

from app.services.auth import controller
from app.services.auth.schemas import UserProfile

router = APIRouter(prefix="/auth", tags=["Authentication"])

router.add_api_route(
    "/login",
    controller.login,
    methods=["POST"],
    response_model=UserProfile,
)
router.add_api_route(
    "/session",
    controller.session,
    methods=["GET"],
    response_model=UserProfile,
)
router.add_api_route(
    "/refresh",
    controller.refresh,
    methods=["POST"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
router.add_api_route(
    "/logout",
    controller.logout,
    methods=["POST"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
