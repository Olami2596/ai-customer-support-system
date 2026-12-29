from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import require_support_agent
from app.schemas.agent import (
    AgentConversationStatusUpdateRequest,
    AgentConversationStatusUpdateResponse,
    AgentCSATRetryResponse,
)
from app.services.conversation_service import (
    ConversationError,
    ConversationNotFoundError,
    ConversationService,
)
from app.services.csat_service import CSATService, CSATError

router = APIRouter(
    prefix="/agent",
    tags=["Support Agent"],
    dependencies=[Depends(require_support_agent)],
)


@lru_cache(maxsize=1)
def get_conversation_service() -> ConversationService:
    return ConversationService()


@lru_cache(maxsize=1)
def get_csat_service() -> CSATService:
    return CSATService()


@router.patch(
    "/conversations/{conversation_id}/status",
    response_model=AgentConversationStatusUpdateResponse,
)
def update_conversation_status(
    conversation_id: str,
    request: AgentConversationStatusUpdateRequest,
    service: ConversationService = Depends(get_conversation_service),
):
    try:
        return service.update_status(
            conversation_id=conversation_id,
            status=request.status,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ConversationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post(
    "/conversations/{conversation_id}/csat/retry",
    response_model=AgentCSATRetryResponse,
)
def retry_csat_survey(
    conversation_id: str,
    conversation_service: ConversationService = Depends(get_conversation_service),
    csat_service: CSATService = Depends(get_csat_service),
):
    try:
        conversation = conversation_service.get_conversation(conversation_id)

        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation was not found.",
            )

        if conversation.get("status") != "resolved":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only resolved conversations can receive CSAT surveys.",
            )

        # Reuse the existing survey record and delivery-state
        # protections implemented in CSATService.
        result = csat_service.issue_survey(conversation)

        return result

    except HTTPException:
        raise

    except (ConversationError, CSATError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
