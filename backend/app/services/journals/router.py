from fastapi import APIRouter, Depends, Response, status

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.services.journals import controller
from app.services.journals.schemas import (
    CreateJournalBatchResponse,
    JournalPage,
    JournalResponse,
)


router = APIRouter(
    prefix="/journals",
    tags=["Journals"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))],
)

router.add_api_route(
    "",
    controller.list_journals,
    methods=["GET"],
    response_model=JournalPage,
)
router.add_api_route(
    "/export",
    controller.export_journals,
    methods=["GET"],
    response_model=list[JournalResponse],
)
router.add_api_route(
    "/batch",
    controller.create_journal_batch,
    methods=["POST"],
    status_code=status.HTTP_201_CREATED,
    response_model=CreateJournalBatchResponse,
)
router.add_api_route(
    "/{journal_id}",
    controller.get_journal,
    methods=["GET"],
    response_model=JournalResponse,
)
router.add_api_route(
    "/{journal_id}",
    controller.update_journal,
    methods=["PUT"],
    response_model=JournalResponse,
)
router.add_api_route(
    "/{journal_id}",
    controller.delete_journal,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
router.add_api_route(
    "/{journal_id}/post",
    controller.post_journal,
    methods=["POST"],
    response_model=JournalResponse,
)
