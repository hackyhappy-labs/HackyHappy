from __future__ import annotations

import asyncio
import re
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy.orm import Session

from ...config import Settings
from ...domain.models import CallLanguage, PhoneCallStatus, ReservationType
from ...domain.phones import normalize_phone_number
from ...persistence.twilio_repository import (
    PhoneCallPreconditionFailed,
    TwilioCallRepository,
    to_phone_call_record,
)
from ...persistence.models import PhoneCallPlanRow, ReservationRow
from .client import (
    CallSubmission,
    TwilioCallClient,
    TwilioOutcomeUnknown,
    TwilioRequestRejected,
    TwilioUnavailable,
)
from .conversation import (
    advance,
    initial_state,
    prompt_for_state,
    reservation_summary,
    outcome_summary,
    twiml_gather,
    twiml_hangup,
)
from .state_machine import (
    ConversationStage,
    map_twilio_status,
)


class TwilioCallService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        client: TwilioCallClient | None = None,
    ):
        self.session = session
        self.settings = settings
        self.client = client
        self.repository = TwilioCallRepository(session)

    async def start(
        self,
        reservation_id: UUID,
        idempotency_key: str,
        admin_actor: str,
    ):
        self._validate_calling_configuration()
        if self.client is None:
            raise TwilioUnavailable("Twilio client is not configured")
        row, created = self.repository.create_queued(
            reservation_id,
            idempotency_key,
            admin_actor,
            self.settings.twilio_approval_max_age_seconds,
        )
        if not created:
            return self._record(row)

        base_url = self.settings.twilio_webhook_public_base_url.rstrip("/")
        if not base_url:
            base_url = "https://mock.invalid"
        voice_url = f"{base_url}/api/v1/webhooks/twilio/voice/{row.id}"
        status_url = f"{base_url}/api/v1/webhooks/twilio/status/{row.id}"
        plan = self.session.get(PhoneCallPlanRow, row.call_plan_id)
        if plan is None:
            return self._record(
                self.repository.mark_submission_failure(
                    UUID(row.id),
                    PhoneCallStatus.REQUIRES_REVIEW,
                    "approved_call_plan_disappeared",
                )
            )

        try:
            submission = await asyncio.to_thread(
                self.client.create_call,
                to_number=plan.entity.phone_number,
                from_number=self.settings.twilio_from_number,
                voice_url=voice_url,
                status_callback_url=status_url,
                max_duration_seconds=self.settings.twilio_max_call_duration_seconds,
            )
        except TwilioRequestRejected as exc:
            row = self.repository.mark_submission_failure(
                UUID(row.id),
                PhoneCallStatus.FAILED,
                "provider_rejected_request",
                external_request_sent=exc.external_request_sent,
            )
        except TwilioUnavailable:
            row = self.repository.mark_submission_failure(
                UUID(row.id), PhoneCallStatus.FAILED, "provider_unavailable"
            )
        except TwilioOutcomeUnknown as exc:
            row = self.repository.mark_submission_failure(
                UUID(row.id),
                PhoneCallStatus.REQUIRES_REVIEW,
                "provider_outcome_unknown",
                external_request_sent=exc.external_request_sent,
            )
        else:
            row = self._save_submission(row.id, submission)
        return self._record(row)

    def _record(self, row):
        return to_phone_call_record(
            row, self.repository.business_name_for_call(row)
        )

    def _validate_calling_configuration(self) -> None:
        if self.settings.twilio_mock_mode:
            return
        if not self.settings.twilio_enabled:
            raise TwilioUnavailable("Twilio calling is disabled")
        if (
            not self.settings.twilio_account_sid
            or not re.fullmatch(r"AC[a-fA-F0-9]{32}", self.settings.twilio_account_sid)
            or not self.settings.twilio_auth_token
            or not self.settings.twilio_from_number
        ):
            raise TwilioUnavailable("Twilio calling is not fully configured")
        try:
            normalized_from_number = normalize_phone_number(
                self.settings.twilio_from_number
            )
            if normalized_from_number != self.settings.twilio_from_number:
                raise ValueError("from number must be normalized")
        except ValueError as exc:
            raise TwilioUnavailable("Twilio calling is not fully configured") from exc
        public_url = urlsplit(self.settings.twilio_webhook_public_base_url)
        if (
            public_url.scheme != "https"
            or not public_url.netloc
            or public_url.username
            or public_url.password
            or public_url.query
            or public_url.fragment
        ):
            raise TwilioUnavailable("Twilio calling is not fully configured")

    def _save_submission(self, call_id: str, submission: CallSubmission):
        mapped_status = map_twilio_status(submission.provider_status)
        if (
            not re.fullmatch(r"CA[a-fA-F0-9]{32}", submission.call_sid)
            or mapped_status is None
            or submission.status != mapped_status
        ):
            return self.repository.mark_submission_failure(
                UUID(call_id),
                PhoneCallStatus.REQUIRES_REVIEW,
                "provider_response_invalid",
                external_request_sent=submission.external_request_sent,
            )
        if submission.status not in {
            PhoneCallStatus.QUEUED,
            PhoneCallStatus.INITIATED,
            PhoneCallStatus.RINGING,
            PhoneCallStatus.IN_PROGRESS,
            PhoneCallStatus.REQUIRES_REVIEW,
        }:
            return self.repository.mark_submission_failure(
                UUID(call_id),
                PhoneCallStatus.REQUIRES_REVIEW,
                "provider_status_unexpected",
                external_request_sent=submission.external_request_sent,
            )
        return self.repository.mark_submission(
            UUID(call_id),
            submission.call_sid,
            submission.provider_status.strip().lower()[:32],
            submission.status.value,
            submission.external_request_sent,
        )

    def apply_status_callback(
        self,
        call_id: UUID,
        call_sid: str,
        provider_status: str,
        event_key: str,
    ):
        if not re.fullmatch(r"CA[a-fA-F0-9]{32}", call_sid):
            raise PhoneCallPreconditionFailed("provider call identity is invalid")
        mapped = map_twilio_status(provider_status)
        if mapped is None:
            raise PhoneCallPreconditionFailed("provider call status is unsupported")
        row, _ = self.repository.apply_status_event(
            call_id, call_sid, provider_status, event_key, mapped
        )
        return self._record(row)

    def voice_turn(
        self,
        call_id: UUID,
        call_sid: str,
        event_key: str,
        speech_result: str | None,
    ) -> str:
        if not re.fullmatch(r"CA[a-fA-F0-9]{32}", call_sid):
            raise PhoneCallPreconditionFailed("provider call identity is invalid")
        row = self.repository.get_by_id(call_id)
        if row is None:
            raise LookupError("phone call not found")
        plan = self.session.get(PhoneCallPlanRow, row.call_plan_id)
        if plan is None:
            raise PhoneCallPreconditionFailed("approved call plan is unavailable")
        try:
            language = CallLanguage(plan.language)
        except ValueError:
            language = CallLanguage.KOREAN
        state = row.conversation_state or initial_state(language)
        state.setdefault("language", language.value)
        if speech_result is not None:
            state = advance(
                state,
                speech_result,
                self._accept_alternatives(row.call_plan_id),
                language,
            )
        state["outcome_summary"] = outcome_summary(state)
        row, _, plan, reservation = self.repository.apply_voice_turn(
            call_id, call_sid, event_key, state
        )
        details = (
            reservation.reservation_details
            or reservation.booking_request
            or reservation.details
        )
        try:
            reservation_type = ReservationType(reservation.reservation_type).value
        except ValueError:
            reservation_type = ""
        summary = reservation_summary(reservation_type, details, language)
        prompt = prompt_for_state(
            row.conversation_state,
            plan.entity.name,
            plan.call_script,
            summary,
            plan.reservation_inquiry,
            plan.questions,
            plan.price_and_condition_limits,
            language,
        )
        if row.conversation_state.get("stage") in {
            ConversationStage.COMPLETED.value,
            ConversationStage.REQUIRES_REVIEW.value,
        }:
            return twiml_hangup(prompt, language)
        action_url = (
            f"{self.settings.twilio_webhook_public_base_url.rstrip('/')}"
            f"/api/v1/webhooks/twilio/voice/{row.id}/gather"
        )
        if not self.settings.twilio_webhook_public_base_url:
            action_url = f"https://mock.invalid/api/v1/webhooks/twilio/voice/{row.id}/gather"
        return twiml_gather(prompt, action_url, language)

    def _accept_alternatives(self, call_plan_id: str) -> bool:
        plan = self.session.get(PhoneCallPlanRow, call_plan_id)
        return bool(plan and plan.accept_alternatives)
