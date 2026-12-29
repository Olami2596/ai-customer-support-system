import base64
import hashlib
import hmac
import json
import time

from app.core.config import settings


class CSATTokenError(Exception):
    pass


class CSATTokenService:

    def __init__(self, secret_key: str | None = None):
        self.secret_key = secret_key or settings.secret_key

        if not self.secret_key:
            raise CSATTokenError("CSAT SECRET_KEY is not configured.")

    @staticmethod
    def _encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode().rstrip("=")

    @staticmethod
    def _decode(value: str) -> bytes:
        padding = "=" * (-len(value) % 4)
        return base64.b64decode(
            value + padding,
            altchars=b"-_",
            validate=True,
        )

    def generate(
        self,
        *,
        conversation_id: str,
        survey_id: str,
    ) -> str:

        if not conversation_id or not survey_id:
            raise CSATTokenError("Conversation ID and survey ID are required.")

        expiry_hours = settings.csat_token_expiry_hours

        if expiry_hours <= 0:
            raise CSATTokenError("CSAT token expiry must be greater than zero.")

        payload = {
            "conversation_id": conversation_id,
            "survey_id": survey_id,
            "exp": int(time.time() + expiry_hours * 3600),
        }

        encoded_payload = self._encode(
            json.dumps(
                payload,
                separators=(",", ":"),
            ).encode("utf-8")
        )

        signature = hmac.new(
            self.secret_key.encode("utf-8"),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()

        return f"{encoded_payload}." f"{self._encode(signature)}"

    def verify(self, token: str) -> dict:

        if not isinstance(token, str) or not token or len(token) > 4096:
            raise CSATTokenError("Invalid CSAT token.")

        try:
            parts = token.split(".")

            if len(parts) != 2:
                raise CSATTokenError("Invalid CSAT token.")

            encoded_payload, encoded_signature = parts

            expected_signature = hmac.new(
                self.secret_key.encode("utf-8"),
                encoded_payload.encode("ascii"),
                hashlib.sha256,
            ).digest()

            supplied_signature = self._decode(encoded_signature)

            if not hmac.compare_digest(
                expected_signature,
                supplied_signature,
            ):
                raise CSATTokenError("Invalid CSAT token.")

            payload = json.loads(self._decode(encoded_payload))

            if not isinstance(payload, dict):
                raise CSATTokenError("Invalid CSAT token.")

            conversation_id = payload.get("conversation_id")
            survey_id = payload.get("survey_id")
            expiry = payload.get("exp")

            if (
                not isinstance(conversation_id, str)
                or not conversation_id
                or not isinstance(survey_id, str)
                or not survey_id
                or isinstance(expiry, bool)
                or not isinstance(expiry, int)
            ):
                raise CSATTokenError("Invalid CSAT token.")

            if expiry <= int(time.time()):
                raise CSATTokenError("CSAT token has expired.")

            return payload

        except CSATTokenError:
            raise

        except Exception as exc:
            raise CSATTokenError("Invalid CSAT token.") from exc
