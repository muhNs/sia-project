from fastapi import APIRouter, Depends

from app.api.v1.health import router as health_router
from app.middleware.authentication import validate_browser_request
from app.services.auth.router import router as auth_router
from app.services.branches.router import router as branches_router
from app.services.coa.router import router as coa_router
from app.services.dashboard.router import router as dashboard_router
from app.services.journals.router import router as journals_router
from app.services.journal_references.router import router as journal_references_router
from app.services.ledger.router import router as ledger_router
from app.services.opening_balance.router import router as opening_balance_router
from app.services.reports.router import router as reports_router
from app.services.users.router import router as users_router
from app.services.ai_agent.router import router as ai_agent_router

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(validate_browser_request)],
)

router.include_router(health_router)
router.include_router(auth_router)
router.include_router(branches_router)
router.include_router(coa_router)
router.include_router(journals_router)
router.include_router(journal_references_router)
router.include_router(ledger_router)
router.include_router(opening_balance_router)
router.include_router(reports_router)
router.include_router(dashboard_router)
router.include_router(users_router)
router.include_router(ai_agent_router)
