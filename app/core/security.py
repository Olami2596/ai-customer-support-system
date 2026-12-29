import secrets

from fastapi import Header, HTTPException, status

from app.core.config import settings


def require_support_agent(
    x_agent_api_key: str | None = Header(
        default=None,
        alias="X-Agent-API-Key",
    ),
) -> None:
    """
    Authenticate support agents using a shared API key.

    This is a basic access-control mechanism for the portfolio
    application. Production systems should use individual agent
    identities and role-based access control.
    """

    expected_key = settings.support_agent_api_key

    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support agent authentication is not configured.",
        )

    if not x_agent_api_key or not secrets.compare_digest(
        x_agent_api_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing agent credentials.",
        )
