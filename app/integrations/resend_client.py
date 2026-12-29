import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class ResendError(Exception):
    """Raised when Resend cannot confirm email delivery."""

    def __init__(self, message: str, *, delivery_uncertain: bool = False):
        super().__init__(message)
        self.delivery_uncertain = delivery_uncertain


class ResendClient:

    API_URL = "https://api.resend.com/emails"

    def __init__(self, client=None):
        self.client = client or httpx.Client(timeout=settings.resend_timeout_seconds)

    @property
    def configured(self) -> bool:
        return bool(settings.resend_api_key and settings.sender_email)

    def send_email(
        self,
        *,
        recipient: str,
        subject: str,
        html: str,
    ) -> dict:

        if not self.configured:
            raise ResendError(
                "Resend is not configured.",
                delivery_uncertain=False,
            )

        payload = {
            "from": settings.sender_email,
            "to": [recipient],
            "subject": subject,
            "html": html,
        }

        try:
            response = self.client.post(
                self.API_URL,
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

            response.raise_for_status()

            try:
                result = response.json()
            except ValueError as exc:
                raise ResendError(
                    "Resend returned an unreadable response.",
                    delivery_uncertain=True,
                ) from exc

            if not isinstance(result, dict) or not result.get("id"):
                raise ResendError(
                    "Resend did not return an email identifier.",
                    delivery_uncertain=True,
                )

            return result

        except ResendError:
            raise

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            logger.error(
                "Resend returned HTTP %s.",
                status_code,
            )

            # A 4xx response is a definite rejection.
            # A 5xx response may have an uncertain delivery outcome.
            uncertain = status_code >= 500

            raise ResendError(
                f"Resend returned HTTP {status_code}.",
                delivery_uncertain=uncertain,
            ) from exc

        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            logger.warning(
                "Resend delivery outcome is uncertain: %s",
                type(exc).__name__,
            )

            raise ResendError(
                "Email delivery outcome is uncertain.",
                delivery_uncertain=True,
            ) from exc
