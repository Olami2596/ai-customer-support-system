from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.support import (
    SupportChatRequest,
    SupportChatResponse,
)
from app.services.support_service import (
    SupportService,
    SupportServiceError,
)

router = APIRouter(tags=["Customer Support"])


@lru_cache(maxsize=1)
def get_support_service() -> SupportService:
    return SupportService()


@router.post(
    "/chat",
    response_model=SupportChatResponse,
)
def chat(
    request: SupportChatRequest,
    service: SupportService = Depends(get_support_service),
):
    try:
        return service.handle_message(request)

    except SupportServiceError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
