from fastapi import APIRouter, Depends

from app.services.dashboard import controller
from app.services.dashboard.schemas import DashboardFiltersResponse, DashboardResponse


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(controller.begin_snapshot)],
    responses={
        401: {"description": "Sesi autentikasi tidak valid"},
        403: {"description": "Peran pengguna tidak diizinkan"},
        409: {"description": "Data jurnal terposting tidak konsisten"},
    },
)
router.add_api_route("", controller.get_dashboard, methods=["GET"], response_model=DashboardResponse)
router.add_api_route("/filters", controller.get_filters, methods=["GET"], response_model=DashboardFiltersResponse)
router.add_api_route("/branches-summary", controller.get_branches_summary, methods=["GET"])
