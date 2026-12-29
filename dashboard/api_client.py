"""Small authenticated client for the NexaFlow support dashboard."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx


class DashboardAPIError(RuntimeError):
    """Raised when the support API cannot serve a dashboard request."""


class DashboardAPIClient:

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: float = 20.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.headers = {"X-Agent-API-Key": api_key}
        self.timeout = timeout

    def _get(
        self,
        path: str,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:

        try:
            response = httpx.get(
                f"{self.base_url}{path}",
                headers=self.headers,
                params=params,
                timeout=self.timeout,
            )

        except httpx.TimeoutException as exc:
            raise DashboardAPIError(
                "The support API took too long to respond. " "Please try again."
            ) from exc

        except httpx.RequestError as exc:
            raise DashboardAPIError(
                "Could not connect to the support API. "
                "Check that FastAPI is running and the API URL is correct."
            ) from exc

        if response.status_code == 401:
            raise DashboardAPIError(
                "Authentication failed. Check the support-agent API key."
            )

        if response.status_code == 503:
            detail = self._detail(response)

            raise DashboardAPIError(
                f"The support API is temporarily unavailable. {detail}".strip()
            )

        if response.status_code == 422:
            raise DashboardAPIError(
                f"The API rejected the requested dates. " f"{self._detail(response)}"
            )

        if response.is_error:
            raise DashboardAPIError(
                f"The support API returned HTTP "
                f"{response.status_code}. {self._detail(response)}"
            )

        try:
            payload = response.json()

        except ValueError as exc:
            raise DashboardAPIError(
                "The support API returned an invalid JSON response."
            ) from exc

        if not isinstance(payload, dict):
            raise DashboardAPIError(
                "The support API returned an unexpected response format."
            )

        return payload

    @staticmethod
    def _detail(response: httpx.Response) -> str:

        try:
            body = response.json()

            detail = body.get("detail", "") if isinstance(body, dict) else ""

            return str(detail)[:300]

        except ValueError:
            return ""

    def get_analytics(
        self,
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:

        return self._get(
            "/api/v1/analytics/summary",
            {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
        )

    def get_weekly_report(
        self,
        week_start: date,
    ) -> dict[str, Any]:

        return self._get(
            "/api/v1/reports/weekly",
            {"week_start": week_start.isoformat()},
        )
