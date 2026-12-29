from datetime import date
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import require_support_agent
from app.schemas.analytics import AnalyticsSummaryResponse
from app.services.analytics_service import (
    AnalyticsError,
    AnalyticsService,
)

router = APIRouter(
    prefix="/analytics",
    tags=["Support Analytics"],
)


@lru_cache(maxsize=1)
def get_analytics_service() -> AnalyticsService:
    return AnalyticsService()


@router.get(
    "/summary",
    response_model=AnalyticsSummaryResponse,
    dependencies=[Depends(require_support_agent)],
)
def get_analytics_summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
):
    try:
        return service.get_summary(
            start_date=start_date,
            end_date=end_date,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except AnalyticsError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
