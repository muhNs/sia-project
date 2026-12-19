from fastapi import APIRouter, Depends, status

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.opening_balance import controller
from app.services.opening_balance.schemas import OpeningBalanceResponse


router = APIRouter(
    prefix="/opening-balance",
    tags=["Opening Balance"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))],
)

router.add_api_route(
    "",
    controller.get_opening_balance,
    methods=["GET"],
    response_model=OpeningBalanceResponse | None,
)
router.add_api_route(
    "",
    controller.create_opening_balance,
    methods=["POST"],
    status_code=status.HTTP_201_CREATED,
    response_model=OpeningBalanceResponse,
)
router.add_api_route(
    "/{journal_id}",
    controller.update_opening_balance,
    methods=["PUT"],
    response_model=OpeningBalanceResponse,
)
router.add_api_route(
    "/{journal_id}/post",
    controller.post_opening_balance,
    methods=["POST"],
    response_model=OpeningBalanceResponse,
)
