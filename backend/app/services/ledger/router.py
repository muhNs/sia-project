from fastapi import APIRouter, Depends

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.ledger import controller
from app.services.ledger.schemas import LedgerExportResponse, LedgerResponse

router = APIRouter(
    prefix="/ledger",
    tags=["Ledger"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))],
)
router.add_api_route("", controller.get_ledger, methods=["GET"], response_model=LedgerResponse)
router.add_api_route(
    "/export", controller.export_ledger, methods=["GET"], response_model=LedgerExportResponse
)
