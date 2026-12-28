import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.classification import (
    ClassificationRequest,
    ClassificationResponse,
)
from app.services.classification_service import (
    ClassificationError,
    ClassificationService,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Classification"])


def get_classification_service() -> ClassificationService:
    return ClassificationService()


@router.post(
    "/classify",
    response_model=ClassificationResponse,
    status_code=status.HTTP_200_OK,
)
def classify_message(
    request: ClassificationRequest,
    service: ClassificationService = Depends(get_classification_service),
):
    try:
        return service.classify(request.message)

    except ClassificationError as exc:
        logger.error("Classification service unavailable.")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The classification service is temporarily unavailable.",
        ) from exc
