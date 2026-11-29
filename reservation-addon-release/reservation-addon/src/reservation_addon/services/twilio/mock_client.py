from __future__ import annotations

from typing import Literal
from uuid import uuid4

from ...domain.models import PhoneCallStatus
from .client import (
    CallSubmission,
    TwilioRequestRejected,
    TwilioUnavailable,
)


class MockTwilioClient:
    def __init__(self, failure: Literal["rejected", "unavailable"] | None = None) -> None:
        self.request_count = 0
        self.failure = failure

    def create_call(
        self,
        *,
        to_number: str,
        from_number: str,
        voice_url: str,
        status_callback_url: str,
        max_duration_seconds: int,
    ) -> CallSubmission:
        self.request_count += 1
        if self.failure == "rejected":
            raise TwilioRequestRejected("Mock provider rejected the request")
        if self.failure == "unavailable":
            raise TwilioUnavailable("Mock provider is unavailable")
        return CallSubmission(
            call_sid=f"CA{uuid4().hex}",
            provider_status="queued",
            status=PhoneCallStatus.QUEUED,
            external_request_sent=False,
        )
