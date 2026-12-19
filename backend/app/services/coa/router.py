from fastapi import APIRouter, Depends, Response, status

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.coa import controller
from app.services.coa.schemas import AccountImportResponse, AccountOptionResponse

router = APIRouter(
    prefix="/coa",
    tags=["Chart of Accounts"],
    dependencies=[
        Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    ],
)

router.add_api_route(
    "", controller.create_account, methods=["POST"], status_code=status.HTTP_201_CREATED
)
router.add_api_route("", controller.get_all_account, methods=["GET"])
router.add_api_route(
    "/import",
    controller.import_accounts,
    methods=["POST"],
    response_model=AccountImportResponse,
)
router.add_api_route(
    "/options",
    controller.get_account_options,
    methods=["GET"],
    response_model=list[AccountOptionResponse],
)
router.add_api_route("/report-groups", controller.get_report_groups, methods=["GET"])
router.add_api_route("/{kode_akun}", controller.get_account_by_id, methods=["GET"])
router.add_api_route("/{kode_akun}", controller.update_account, methods=["PUT"])
router.add_api_route(
    "/{kode_akun}",
    controller.delete_account,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
