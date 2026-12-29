from datetime import date
from functools import lru_cache

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from app.core.security import require_support_agent
from app.schemas.reports import WeeklyReportResponse
from app.services.weekly_report_service import (
    WeeklyReportError,
    WeeklyReportService,
)

router = APIRouter(
    prefix="/reports",
    tags=["Support Reports"],
)


@lru_cache(maxsize=1)
def get_weekly_report_service() -> WeeklyReportService:
    return WeeklyReportService()


@router.get(
    "/weekly",
    response_model=WeeklyReportResponse,
    dependencies=[Depends(require_support_agent)],
)
def get_weekly_report(
    week_start: date | None = Query(
        default=None,
        description=(
            "Monday starting the reporting week. "
            "Defaults to the previous completed week."
        ),
    ),
    service: WeeklyReportService = Depends(get_weekly_report_service),
):

    try:

        return service.generate_report(
            week_start=week_start,
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except WeeklyReportError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
