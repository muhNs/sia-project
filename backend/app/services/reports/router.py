from fastapi import APIRouter, Depends

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.reports import controller
from app.services.reports.schemas import BalanceSheetResponse, ProfitLossResponse


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))],
    responses={
        401: {"description": "Sesi autentikasi tidak valid"},
        403: {"description": "Peran pengguna tidak diizinkan"},
        409: {"description": "Data akun pada jurnal terposting tidak konsisten"},
    },
)
router.add_api_route(
    "/profit-loss", controller.get_profit_loss, methods=["GET"], response_model=ProfitLossResponse
)
router.add_api_route(
    "/balance-sheet", controller.get_balance_sheet, methods=["GET"], response_model=BalanceSheetResponse
)
