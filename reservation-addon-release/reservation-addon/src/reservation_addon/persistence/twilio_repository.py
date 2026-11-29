from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..domain.models import (
    PhoneCallAvailability,
    PhoneCallOwnerRecord,
    PhoneCallRecord,
    PhoneCallStatus,
    ReservationStatus,
    ReservationType,
)
from ..domain.phones import normalize_phone_number
from ..domain.snapshots import reservation_request_fingerprint
from ..providers.adapters import get_adapter
from .models import (
    BusinessEntityRow,
    PhoneCallPlanEventRow,
    PhoneCallPlanRow,
    PhoneCallRow,
    PhoneCallWebhookEventRow,
    ReservationEventRow,
    ReservationRow,
)
from .repository import latest_phone_approval, phone_approval_expired


class PhoneCallConflict(ValueError):
    pass


class PhoneCallPreconditionFailed(ValueError):
    pass


def to_phone_call_record(
    row: PhoneCallRow, business_name: str | None = None
) -> PhoneCallRecord:
    return PhoneCallRecord(
        id=UUID(row.id),
        reservation_id=UUID(row.reservation_id),
        call_plan_id=UUID(row.call_plan_id),
        business_name=business_name,
        call_sid=row.twilio_call_sid,
        status=PhoneCallStatus(row.status),
        provider_status=row.provider_status,
        created_at=_aware(row.created_at),
        initiated_at=_aware(row.initiated_at),
        started_at=_aware(row.started_at),
        ended_at=_aware(row.ended_at),
        availability=PhoneCallAvailability(row.availability),
        booking_confirmed=row.booking_confirmed,
        alternative_schedule=row.alternative_schedule,
        reservation_reference=row.reservation_reference,
        requires_review=row.requires_review,
        failure_code=row.failure_code,
        external_request_sent=row.external_request_sent,
        outcome_summary=(
            row.conversation_state.get("outcome_summary")
            if isinstance(row.conversation_state, dict)
            and isinstance(row.conversation_state.get("outcome_summary"), str)
            else None
        ),
    )


def to_phone_call_owner_record(
    row: PhoneCallRow,
    business_name: str,
    reservation: ReservationRow,
    language: str = "ko-KR",
) -> PhoneCallOwnerRecord:
    from ..services.twilio.conversation import outcome_summary

    state = row.conversation_state if isinstance(row.conversation_state, dict) else {}
    state.setdefault("language", language)
    if row.requires_review and not state.get("requires_review"):
        state = {**state, "requires_review": True}
    language = state.get("language", "ko-KR")
    actions = {
        "ko-KR": (
            "업체의 확정 답변을 관리자 검토 및 증거 확인 후 예약 상태에 반영해야 합니다.",
            "통화 결과를 관리자가 확인해야 합니다.",
            "예약이 기존 증거 검증 절차를 거쳐 확정되었습니다.",
            "관리자가 결과를 확인하고 필요한 경우 별도 승인 절차를 진행해야 합니다.",
            "통화가 종료된 뒤 결과가 정리됩니다.",
        ),
        "en-US": (
            "An administrator must review the provider's statement and verify evidence before updating the reservation.",
            "An administrator must review the call outcome.",
            "The reservation was confirmed through the existing evidence-verification process.",
            "An administrator must review the result and separately approve any follow-up.",
            "The result will be available when the call ends.",
        ),
        "ja-JP": (
            "予約状態を更新する前に、管理者が回答と証拠を確認する必要があります。",
            "通話結果は管理者の確認が必要です。",
            "既存の証拠確認手続きにより予約が確定しました。",
            "管理者が結果を確認し、必要な場合は別途承認する必要があります。",
            "通話終了後に結果が確認できます。",
        ),
        "zh-CN": (
            "更新预约状态前，管理员必须审核商家答复并验证证据。",
            "通话结果需要管理员审核。",
            "预约已通过现有证据核验流程确认。",
            "管理员必须审核结果，并单独批准后续操作。",
            "通话结束后将提供结果。",
        ),
    }.get(language, (
        "관리자가 통화 결과를 확인해야 합니다.",
        "관리자가 통화 결과를 확인해야 합니다.",
        "예약이 기존 증거 검증 절차를 거쳐 확정되었습니다.",
        "관리자가 결과를 확인하고 필요한 경우 별도 승인 절차를 진행해야 합니다.",
        "통화가 종료된 뒤 결과가 정리됩니다.",
    ))
    needs_evidence_review, needs_admin_review, reviewed, follow_up, in_progress = actions
    summary = state.get("outcome_summary")
    if not isinstance(summary, str) or not summary:
        summary = outcome_summary(state)
    if reservation.status == ReservationStatus.CONFIRMED.value:
        next_action = reviewed
        admin_review_status = "reviewed"
    elif row.booking_confirmed is True:
        next_action = needs_evidence_review
        admin_review_status = "pending_evidence_review"
    elif row.requires_review:
        next_action = needs_admin_review
        admin_review_status = "requires_review"
    elif row.status in {
        PhoneCallStatus.FAILED.value,
        PhoneCallStatus.NO_ANSWER.value,
        PhoneCallStatus.BUSY.value,
        PhoneCallStatus.CANCELLED.value,
    }:
        next_action = follow_up
        admin_review_status = "pending"
    else:
        next_action = in_progress
        admin_review_status = "pending"
    reference = row.reservation_reference if row.booking_confirmed is True else None
    return PhoneCallOwnerRecord(
        id=UUID(row.id),
        reservation_id=UUID(row.reservation_id),
        business_name=business_name,
        status=PhoneCallStatus(row.status),
        reservation_status=ReservationStatus(reservation.status),
        created_at=_aware(row.created_at),
        initiated_at=_aware(row.initiated_at),
        started_at=_aware(row.started_at),
        ended_at=_aware(row.ended_at),
        availability=PhoneCallAvailability(row.availability),
        booking_confirmed=row.booking_confirmed,
        alternative_schedule=row.alternative_schedule,
        reservation_reference=reference,
        requires_review=row.requires_review,
        outcome_summary=summary[:1000],
        next_action=next_action,
        evidence_status=(
            "verified"
            if reservation.status == ReservationStatus.CONFIRMED.value
            and reservation.confirmation_evidence is not None
            else "not_verified"
        ),
        admin_review_status=admin_review_status,
    )


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class TwilioCallRepository:
    ELIGIBLE_RESERVATION_STATUSES = {
        ReservationStatus.AWAITING_ADMIN.value,
        ReservationStatus.PENDING_CONFIRMATION.value,
    }

    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, call_id: UUID) -> PhoneCallRow | None:
        return self.session.get(PhoneCallRow, str(call_id))

    def get_by_reservation(self, reservation_id: UUID) -> PhoneCallRow | None:
        return self.session.scalar(
            select(PhoneCallRow).where(
                PhoneCallRow.reservation_id == str(reservation_id)
            )
        )

    def business_name_for_call(self, row: PhoneCallRow) -> str | None:
        plan = self.session.get(PhoneCallPlanRow, row.call_plan_id)
        return plan.entity.name if plan is not None and plan.entity is not None else None

    def create_queued(
        self,
        reservation_id: UUID,
        idempotency_key: str,
        admin_actor: str,
        approval_max_age_seconds: int = 86400,
    ) -> tuple[PhoneCallRow, bool]:
        existing_key = self.session.scalar(
            select(PhoneCallRow).where(PhoneCallRow.idempotency_key == idempotency_key)
        )
        if existing_key is not None:
            if existing_key.reservation_id != str(reservation_id):
                raise PhoneCallConflict(
                    "idempotency key is already associated with another request"
                )
            return existing_key, False

        existing_call = self.get_by_reservation(reservation_id)
        if existing_call is not None:
            raise PhoneCallConflict("a phone call attempt already exists for this reservation")

        reservation = self.session.get(ReservationRow, str(reservation_id))
        if reservation is None:
            raise LookupError("reservation not found")
        if not reservation.owner_id:
            raise PhoneCallPreconditionFailed("reservation owner is unknown")
        if reservation.status not in self.ELIGIBLE_RESERVATION_STATUSES:
            raise PhoneCallPreconditionFailed("reservation is not in an eligible state")
        if reservation.phone_approval_status != "approved":
            raise PhoneCallPreconditionFailed("administrator phone approval is required")

        plan = self.session.scalar(
            select(PhoneCallPlanRow).where(
                PhoneCallPlanRow.reservation_id == reservation.id
            )
        )
        if plan is None:
            raise PhoneCallPreconditionFailed("approved call plan is required")
        entity = self.session.get(BusinessEntityRow, plan.entity_id)
        if entity is None:
            raise PhoneCallPreconditionFailed("business phone record is unavailable")
        approval = latest_phone_approval(self.session, plan.id)
        if approval is None or approval.decision != "approved":
            raise PhoneCallPreconditionFailed("approved decision record is required")
        if phone_approval_expired(approval, approval_max_age_seconds):
            claimed = self.session.execute(
                update(ReservationRow)
                .where(
                    ReservationRow.id == reservation.id,
                    ReservationRow.phone_approval_status == "approved",
                )
                .values(phone_approval_status="expired")
            )
            if claimed.rowcount != 1:
                self.session.rollback()
                raise PhoneCallPreconditionFailed(
                    "phone approval changed while checking its expiry"
                )
            payload = {"from": "approved", "to": "expired"}
            self.session.add(
                PhoneCallPlanEventRow(
                    call_plan_id=plan.id,
                    event_type="approval_expired",
                    actor="system",
                    payload=payload,
                )
            )
            self.session.add(
                ReservationEventRow(
                    reservation_id=reservation.id,
                    event_type="phone_approval_expired",
                    actor="system",
                    payload=payload,
                )
            )
            self.session.commit()
            raise PhoneCallPreconditionFailed("administrator phone approval has expired")
        if not entity.admin_verified:
            raise PhoneCallPreconditionFailed("business phone number is not verified")
        if reservation.kind != "general" or reservation.business_type == "other":
            raise PhoneCallPreconditionFailed("reservation type is not supported for phone calls")
        if reservation.entity_id != entity.id or plan.entity_id != entity.id:
            raise PhoneCallPreconditionFailed("reservation and approved business do not match")
        if reservation.reservation_type not in {
            ReservationType.HOTEL.value,
            ReservationType.RESTAURANT.value,
            ReservationType.HOSPITAL.value,
        }:
            raise PhoneCallPreconditionFailed(
                "reservation details are not supported for phone calls"
            )
        try:
            normalized_phone = normalize_phone_number(entity.phone_number)
            details = (
                reservation.reservation_details
                or reservation.booking_request
                or reservation.details
            )
            get_adapter(ReservationType(reservation.reservation_type)).validate(details)
        except (LookupError, ValueError, TypeError) as exc:
            raise PhoneCallPreconditionFailed(
                "reservation details or business phone number are invalid"
            ) from exc
        if normalized_phone != entity.phone_number or approval.phone_snapshot != normalized_phone:
            raise PhoneCallPreconditionFailed("approved phone number has changed")
        expected_snapshot = {
            "business_name": entity.name,
            "phone_number": entity.phone_number,
            "reservation_inquiry": plan.reservation_inquiry,
            "call_script": plan.call_script,
            "questions": plan.questions,
            "price_and_condition_limits": plan.price_and_condition_limits,
            "accept_alternatives": plan.accept_alternatives,
        }
        if "language" in approval.call_plan_snapshot:
            expected_snapshot["language"] = plan.language
        if "reservation_request_fingerprint" in approval.call_plan_snapshot:
            expected_snapshot["reservation_request_fingerprint"] = (
                reservation_request_fingerprint(reservation)
            )
        if approval.call_plan_snapshot != expected_snapshot:
            raise PhoneCallPreconditionFailed(
                "approved reservation or call plan has changed"
            )

        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.owner_id == reservation.owner_id,
                ReservationRow.status.in_(self.ELIGIBLE_RESERVATION_STATUSES),
                ReservationRow.phone_approval_status == "approved",
            )
            .values(phone_approval_status="calling")
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise PhoneCallPreconditionFailed("reservation or approval changed concurrently")

        row = PhoneCallRow(
            id=str(uuid4()),
            reservation_id=reservation.id,
            call_plan_id=plan.id,
            idempotency_key=idempotency_key,
            status=PhoneCallStatus.QUEUED.value,
            availability=PhoneCallAvailability.UNKNOWN.value,
            conversation_state={},
            external_request_sent=False,
        )
        self.session.add(row)
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type="phone_call_queued",
                actor=admin_actor,
                payload={"phone_call_id": row.id, "status": row.status},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="phone_call_queued",
                actor=admin_actor,
                payload={"phone_call_id": row.id, "status": row.status},
            )
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            existing_key = self.session.scalar(
                select(PhoneCallRow).where(
                    PhoneCallRow.idempotency_key == idempotency_key
                )
            )
            if existing_key is not None and existing_key.reservation_id == str(reservation_id):
                return existing_key, False
            if self.get_by_reservation(reservation_id) is not None:
                raise PhoneCallConflict(
                    "a phone call attempt already exists for this reservation"
                ) from exc
            raise PhoneCallConflict("phone call request conflicts with an existing request") from exc
        self.session.refresh(row)
        return row, True

    def mark_submission(
        self,
        call_id: UUID,
        call_sid: str,
        provider_status: str,
        status: str,
        external: bool,
    ) -> PhoneCallRow:
        row = self.get_by_id(call_id)
        if row is None:
            raise LookupError("phone call not found")
        if (
            row.twilio_call_sid is not None
            and row.twilio_call_sid != call_sid
        ):
            row.status = PhoneCallStatus.REQUIRES_REVIEW.value
            row.requires_review = True
            row.failure_code = "provider_call_sid_mismatch"
            row.ended_at = datetime.now(timezone.utc)
            self.session.commit()
            self.session.refresh(row)
            return row
        row.twilio_call_sid = call_sid
        if row.status == PhoneCallStatus.QUEUED.value and row.provider_status is None:
            row.provider_status = provider_status
            row.status = status
        row.initiated_at = row.initiated_at or datetime.now(timezone.utc)
        row.external_request_sent = external
        if row.status == PhoneCallStatus.REQUIRES_REVIEW.value:
            row.requires_review = True
            row.failure_code = "provider_status_unrecognized"
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="phone_call_submitted",
                actor="twilio",
                payload={"phone_call_id": row.id, "status": row.status},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row

    def mark_submission_failure(
        self,
        call_id: UUID,
        status: PhoneCallStatus,
        failure_code: str,
        external_request_sent: bool = False,
    ) -> PhoneCallRow:
        row = self.get_by_id(call_id)
        if row is None:
            raise LookupError("phone call not found")
        row.status = status.value
        row.failure_code = failure_code
        row.requires_review = status == PhoneCallStatus.REQUIRES_REVIEW
        row.external_request_sent = external_request_sent
        row.ended_at = datetime.now(timezone.utc)
        if status in {PhoneCallStatus.FAILED, PhoneCallStatus.REQUIRES_REVIEW}:
            self._record_approval_progress(row, "call_failed")
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="phone_call_submission_failed",
                actor="twilio",
                payload={"phone_call_id": row.id, "status": row.status},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row

    def apply_status_event(
        self,
        call_id: UUID,
        call_sid: str,
        provider_status: str,
        event_key: str,
        mapped_status: PhoneCallStatus,
    ) -> tuple[PhoneCallRow, bool]:
        row = self.get_by_id(call_id)
        if row is None:
            raise LookupError("phone call not found")
        self._bind_call_sid(row, call_sid)
        if self._event_seen(event_key):
            return row, False
        self._add_event(row.id, event_key, "status", provider_status)
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            row = self.get_by_id(call_id)
            if row is None:
                raise LookupError("phone call not found")
            return row, False
        self.session.refresh(row)
        current = PhoneCallStatus(row.status)
        if not _can_transition(current, mapped_status):
            self.session.commit()
            self.session.refresh(row)
            return row, False
        previous = row.status
        row.status = mapped_status.value
        row.provider_status = provider_status
        now = datetime.now(timezone.utc)
        if mapped_status == PhoneCallStatus.IN_PROGRESS and row.started_at is None:
            row.started_at = now
        if mapped_status in {
            PhoneCallStatus.COMPLETED,
            PhoneCallStatus.NO_ANSWER,
            PhoneCallStatus.BUSY,
            PhoneCallStatus.FAILED,
            PhoneCallStatus.CANCELLED,
            PhoneCallStatus.REQUIRES_REVIEW,
        }:
            row.ended_at = now
        if mapped_status in {
            PhoneCallStatus.NO_ANSWER,
            PhoneCallStatus.BUSY,
            PhoneCallStatus.REQUIRES_REVIEW,
        }:
            row.requires_review = True
        if mapped_status == PhoneCallStatus.COMPLETED and row.booking_confirmed is None:
            row.requires_review = True
        if mapped_status in {
            PhoneCallStatus.COMPLETED,
            PhoneCallStatus.NO_ANSWER,
            PhoneCallStatus.BUSY,
            PhoneCallStatus.FAILED,
            PhoneCallStatus.CANCELLED,
            PhoneCallStatus.REQUIRES_REVIEW,
        }:
            self._record_approval_progress(
                row,
                "call_completed"
                if mapped_status == PhoneCallStatus.COMPLETED
                else "call_failed",
            )
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="phone_call_status_changed",
                actor="twilio",
                payload={"phone_call_id": row.id, "from": previous, "to": row.status},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row, True

    def apply_voice_turn(
        self,
        call_id: UUID,
        call_sid: str,
        event_key: str,
        state: dict,
    ) -> tuple[PhoneCallRow, bool, PhoneCallPlanRow, ReservationRow]:
        row = self.get_by_id(call_id)
        if row is None:
            raise LookupError("phone call not found")
        self._bind_call_sid(row, call_sid)
        plan = self.session.get(PhoneCallPlanRow, row.call_plan_id)
        reservation = self.session.get(ReservationRow, row.reservation_id)
        if plan is None or reservation is None:
            raise PhoneCallPreconditionFailed("phone call context is unavailable")
        if self._event_seen(event_key):
            return row, False, plan, reservation
        if row.status not in {
            PhoneCallStatus.QUEUED.value,
            PhoneCallStatus.INITIATED.value,
            PhoneCallStatus.RINGING.value,
            PhoneCallStatus.IN_PROGRESS.value,
        }:
            raise PhoneCallPreconditionFailed("phone call is not active")
        if row.conversation_state.get("stage") in {"completed", "requires_review"}:
            raise PhoneCallPreconditionFailed("phone conversation is already finished")
        self._add_event(row.id, event_key, "voice", None)
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            row = self.get_by_id(call_id)
            if row is None:
                raise LookupError("phone call not found")
            plan = self.session.get(PhoneCallPlanRow, row.call_plan_id)
            reservation = self.session.get(ReservationRow, row.reservation_id)
            if plan is None or reservation is None:
                raise PhoneCallPreconditionFailed("phone call context is unavailable")
            return row, False, plan, reservation
        self.session.refresh(row)
        if row.status not in {
            PhoneCallStatus.QUEUED.value,
            PhoneCallStatus.INITIATED.value,
            PhoneCallStatus.RINGING.value,
            PhoneCallStatus.IN_PROGRESS.value,
        } or row.conversation_state.get("stage") in {"completed", "requires_review"}:
            raise PhoneCallPreconditionFailed("phone call is no longer active")
        row.conversation_state = state
        availability = state.get("availability")
        if availability in {value.value for value in PhoneCallAvailability}:
            row.availability = availability
        confirmed = state.get("booking_confirmed")
        if isinstance(confirmed, bool):
            row.booking_confirmed = confirmed
        alternative = state.get("alternative_schedule")
        if isinstance(alternative, str) and len(alternative) <= 120:
            row.alternative_schedule = alternative[:120]
        reference = state.get("reservation_reference")
        if (
            isinstance(reference, str)
            and len(reference) <= 32
            and re.fullmatch(r"[A-Za-z0-9-]{3,32}", reference)
        ):
            row.reservation_reference = reference
        if row.status in {
            PhoneCallStatus.QUEUED.value,
            PhoneCallStatus.INITIATED.value,
            PhoneCallStatus.RINGING.value,
        }:
            row.status = PhoneCallStatus.IN_PROGRESS.value
            row.started_at = row.started_at or datetime.now(timezone.utc)
        if state.get("requires_review") is True:
            row.requires_review = True
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="phone_call_outcome_recorded",
                actor="twilio",
                payload={
                    "phone_call_id": row.id,
                    "availability": row.availability,
                    "booking_confirmed": row.booking_confirmed,
                    "requires_review": row.requires_review,
                },
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row, True, plan, reservation

    def _event_seen(self, event_key: str) -> bool:
        return (
            self.session.scalar(
                select(PhoneCallWebhookEventRow.id).where(
                    PhoneCallWebhookEventRow.event_key == event_key
                )
            )
            is not None
        )

    def _bind_call_sid(self, row: PhoneCallRow, call_sid: str) -> None:
        if row.twilio_call_sid is None:
            self.session.execute(
                update(PhoneCallRow)
                .where(
                    PhoneCallRow.id == row.id,
                    PhoneCallRow.twilio_call_sid.is_(None),
                    PhoneCallRow.status == PhoneCallStatus.QUEUED.value,
                )
                .values(twilio_call_sid=call_sid)
            )
            self.session.refresh(row)
            if row.twilio_call_sid != call_sid:
                raise PhoneCallPreconditionFailed("call identity is not established")
        elif row.twilio_call_sid != call_sid:
            raise PhoneCallPreconditionFailed("call identity does not match")

    def _add_event(
        self,
        call_id: str,
        event_key: str,
        event_type: str,
        provider_status: str | None,
    ) -> None:
        self.session.add(
            PhoneCallWebhookEventRow(
                phone_call_id=call_id,
                event_key=event_key,
                event_type=event_type,
                provider_status=provider_status,
            )
        )

    def _record_approval_progress(self, row: PhoneCallRow, target: str) -> None:
        reservation = self.session.get(ReservationRow, row.reservation_id)
        if reservation is None or reservation.phone_approval_status != "calling":
            return
        reservation.phone_approval_status = target
        payload = {
            "phone_call_id": row.id,
            "from": "calling",
            "to": target,
        }
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=row.call_plan_id,
                event_type=f"status_{target}",
                actor="twilio",
                payload=payload,
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="phone_call_approval_status_changed",
                actor="twilio",
                payload=payload,
            )
        )


def _can_transition(current: PhoneCallStatus, target: PhoneCallStatus) -> bool:
    from ..services.twilio.state_machine import can_transition_call

    return can_transition_call(current, target)
