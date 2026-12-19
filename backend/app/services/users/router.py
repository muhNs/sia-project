from fastapi import APIRouter, Depends, Response, status

from app.services.users import controller
from app.services.users.schemas import UserPage, UserResponse

router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(controller.require_admin)],
)

router.add_api_route(
    "",
    controller.list_users,
    methods=["GET"],
    response_model=UserPage,
)
router.add_api_route(
    "/{user_id}",
    controller.get_user_by_id,
    methods=["GET"],
    response_model=UserResponse,
)
router.add_api_route(
    "",
    controller.create_user,
    methods=["POST"],
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/{user_id}",
    controller.update_user,
    methods=["PUT"],
    response_model=UserResponse,
)
router.add_api_route(
    "/{user_id}/status",
    controller.update_user_status,
    methods=["PATCH"],
    response_model=UserResponse,
)
router.add_api_route(
    "/{user_id}/reset-password",
    controller.reset_password,
    methods=["POST"],
    response_class=Response,
    status_code=status.HTTP_204_NO_CONTENT,
)
