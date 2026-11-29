from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...config import Settings
from ...domain.models import PhoneCallStatus


class TwilioUnavailable(RuntimeError):
    pass


class TwilioRequestRejected(RuntimeError):
    def __init__(self, message: str, external_request_sent: bool = False):
        super().__init__(message)
        self.external_request_sent = external_request_sent


class TwilioOutcomeUnknown(RuntimeError):
    def __init__(self, message: str, external_request_sent: bool = False):
        super().__init__(message)
        self.external_request_sent = external_request_sent


@dataclass(frozen=True)
class CallSubmission:
    call_sid: str
    provider_status: str
    status: PhoneCallStatus
    external_request_sent: bool


class TwilioCallClient(Protocol):
    def create_call(
        self,
        *,
        to_number: str,
        from_number: str,
        voice_url: str,
        status_callback_url: str,
        max_duration_seconds: int,
    ) -> CallSubmission: ...


class TwilioRestClient:
    def __init__(self, account_sid: str, auth_token: str):
        if not account_sid or not auth_token:
            raise TwilioUnavailable("Twilio credentials are not configured")
        self.account_sid = account_sid
        self.auth_token = auth_token

    def create_call(
        self,
        *,
        to_number: str,
        from_number: str,
        voice_url: str,
        status_callback_url: str,
        max_duration_seconds: int,
    ) -> CallSubmission:
        try:
            import requests
            from twilio.base.exceptions import TwilioException, TwilioRestException
            from twilio.rest import Client
        except ImportError as exc:
            raise TwilioUnavailable("Twilio SDK is not installed") from exc

        try:
            call = Client(self.account_sid, self.auth_token).calls.create(
                to=to_number,
                from_=from_number,
                url=voice_url,
                method="POST",
                status_callback=status_callback_url,
                status_callback_method="POST",
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                time_limit=max_duration_seconds,
            )
        except TwilioRestException as exc:
            provider_status = getattr(exc, "status", None)
            if isinstance(provider_status, int) and 400 <= provider_status < 500:
                raise TwilioRequestRejected(
                    "Twilio rejected the call request",
                    external_request_sent=True,
                ) from exc
            raise TwilioOutcomeUnknown(
                "Twilio call submission outcome is unknown",
                external_request_sent=True,
            ) from exc
        except (requests.RequestException, OSError) as exc:
            raise TwilioOutcomeUnknown(
                "Twilio call submission outcome is unknown",
                external_request_sent=True,
            ) from exc
        except TwilioException as exc:
            raise TwilioOutcomeUnknown(
                "Twilio call submission outcome is unknown",
                external_request_sent=True,
            ) from exc

        status_value = str(call.status or "queued")
        from .state_machine import map_twilio_status

        status = map_twilio_status(status_value) or PhoneCallStatus.REQUIRES_REVIEW
        return CallSubmission(
            call_sid=str(call.sid),
            provider_status=status_value,
            status=status,
            external_request_sent=True,
        )


def build_twilio_client(settings: Settings) -> TwilioCallClient:
    if settings.twilio_mock_mode:
        from .mock_client import MockTwilioClient

        return MockTwilioClient()
    if not settings.twilio_enabled:
        raise TwilioUnavailable("Twilio calling is disabled")
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        raise TwilioUnavailable("Twilio credentials are not configured")
    return TwilioRestClient(settings.twilio_account_sid, settings.twilio_auth_token)
