from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..domain.models import (
    ApprovalDecision,
    ConfirmationEvidence,
    ProviderOperationRecord,
    ProviderOperationStatus,
    ProviderOperationType,
    ProviderResultStatus,
    ReservationStatus,
    ReservationType,
)
from ..domain.snapshots import provider_operation_fingerprint
from ..domain.transitions import can_transition
from ..providers.adapters import get_adapter
from .models import (
    ProviderApprovalRow,
    ProviderOperationRow,
    ReservationEventRow,
    ReservationRow,
)


class ProviderOperationConflict(ValueError):
    pass


class ProviderOperationPreconditionFailed(ValueError):
    pass


ACTIVE_OPERATION_STATUSES = {
    ProviderOperationStatus.QUEUED.value,
    ProviderOperationStatus.DISPATCHING.value,
    ProviderOperationStatus.SUBMITTED.value,
    ProviderOperationStatus.PENDING_CONFIRMATION.value,
    ProviderOperationStatus.UNKNOWN.value,
}


def to_provider_operation_record(row: ProviderOperationRow) -> ProviderOperationRecord:
    evidence = (
        ConfirmationEvidence.model_validate(row.evidence)
        if row.evidence is not None
        else None
    )
    return ProviderOperationRecord(
        id=UUID(row.id),
        reservation_id=UUID(row.reservation_id),
        approval_id=UUID(row.approval_id),
        operation=ProviderOperationType(row.operation),
        status=ProviderOperationStatus(row.status),
        attempt=row.attempt,
        provider_status=(
            ProviderResultStatus(row.provider_status) if row.provider_status else None
        ),
        provider_reference=row.provider_reference,
        reservation_number=row.reservation_number,
        summary=row.summary,
        external_request_sent=row.external_request_sent,
        failure_code=row.failure_code,
        evidence=evidence,
        created_at=_aware(row.created_at),
        updated_at=_aware(row.updated_at),
    )


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class ProviderOperationRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_operation(self, operation_id: UUID) -> ProviderOperationRow | None:
        return self.session.get(ProviderOperationRow, str(operation_id))

    def get_operation_for_reservation(
        self, reservation_id: UUID, operation_id: UUID
    ) -> ProviderOperationRow | None:
        return self.session.scalar(
            select(ProviderOperationRow).where(
                ProviderOperationRow.id == str(operation_id),
                ProviderOperationRow.reservation_id == str(reservation_id),
            )
        )

    def latest_submit(self, reservation_id: str) -> ProviderOperationRow | None:
        return self.session.scalar(
            select(ProviderOperationRow)
            .where(
                ProviderOperationRow.reservation_id == reservation_id,
                ProviderOperationRow.operation == ProviderOperationType.SUBMIT.value,
            )
            .order_by(ProviderOperationRow.created_at.desc())
            .limit(1)
        )

    def list_operations(self, reservation_id: UUID) -> list[ProviderOperationRow]:
        return list(
            self.session.scalars(
                select(ProviderOperationRow)
                .where(ProviderOperationRow.reservation_id == str(reservation_id))
                .order_by(ProviderOperationRow.created_at, ProviderOperationRow.id)
            ).all()
        )

    def approve(
        self,
        reservation_id: UUID,
        operation: ProviderOperationType,
        decision: ApprovalDecision,
        idempotency_key: str,
        actor: str,
        target_operation_id: UUID | None = None,
        change_request: dict | None = None,
    ) -> tuple[ProviderApprovalRow, bool]:
        change_request = change_request or {}
        existing = self.session.scalar(
            select(ProviderApprovalRow).where(
                ProviderApprovalRow.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            same_request = (
                existing.reservation_id == str(reservation_id)
                and existing.operation == operation.value
                and existing.decision == decision.value
                and existing.target_operation_id
                == (str(target_operation_id) if target_operation_id else None)
                and existing.change_request == change_request
            )
            if same_request:
                return existing, False
            raise ProviderOperationConflict(
                "provider approval idempotency key was already used"
            )

        reservation = self.session.get(ReservationRow, str(reservation_id))
        if reservation is None:
            raise LookupError("reservation not found")
        try:
            adapter = get_adapter(ReservationType(reservation.reservation_type))
        except (ValueError, LookupError) as exc:
            raise ProviderOperationPreconditionFailed(
                "no provider adapter is registered for this reservation"
            ) from exc
        if operation == ProviderOperationType.SUBMIT and decision == ApprovalDecision.APPROVED:
            details = (
                reservation.reservation_details
                or reservation.booking_request
                or reservation.rail_request
                or reservation.details
            )
            try:
                adapter.validate(details or {})
            except (ValidationError, ValueError) as exc:
                raise ProviderOperationPreconditionFailed(
                    "reservation details are incomplete or invalid"
                ) from exc
        if operation == ProviderOperationType.SUBMIT:
            self._validate_submit_approval(reservation, decision)
        else:
            self._validate_followup_approval(
                reservation, operation, target_operation_id, decision
            )

        snapshot_hash = provider_operation_fingerprint(
            reservation,
            operation.value,
            str(target_operation_id) if target_operation_id else None,
            change_request,
            self._target_operation_snapshot(
                self.get_operation_for_reservation(
                    reservation_id, target_operation_id
                )
                if target_operation_id
                else None
            ),
        )
        row = ProviderApprovalRow(
            id=str(uuid4()),
            reservation_id=reservation.id,
            idempotency_key=idempotency_key,
            operation=operation.value,
            decision=decision.value,
            reservation_snapshot_hash=snapshot_hash,
            target_operation_id=(
                str(target_operation_id) if target_operation_id else None
            ),
            change_request=change_request,
            decided_by=actor,
        )
        self.session.add(row)
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="provider_operation_approval_decided",
                actor=actor,
                payload={
                    "approval_id": row.id,
                    "operation": operation.value,
                    "decision": decision.value,
                    "provider_type": reservation.reservation_type,
                    "supported": self._operation_supported(adapter, operation),
                },
            )
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            existing = self.session.scalar(
                select(ProviderApprovalRow).where(
                    ProviderApprovalRow.idempotency_key == idempotency_key
                )
            )
            if existing is not None:
                same_request = (
                    existing.reservation_id == str(reservation_id)
                    and existing.operation == operation.value
                    and existing.decision == decision.value
                    and existing.target_operation_id
                    == (str(target_operation_id) if target_operation_id else None)
                    and existing.change_request == change_request
                )
                if same_request:
                    return existing, False
            raise ProviderOperationConflict(
                "provider approval conflicts with another request"
            ) from exc
        self.session.refresh(row)
        return row, True

    def start_operation(
        self,
        reservation_id: UUID,
        approval_id: UUID,
        idempotency_key: str,
        actor: str,
    ) -> tuple[ProviderOperationRow, ProviderApprovalRow, ReservationRow, bool]:
        existing = self.session.scalar(
            select(ProviderOperationRow).where(
                ProviderOperationRow.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            if (
                existing.reservation_id != str(reservation_id)
                or existing.approval_id != str(approval_id)
            ):
                raise ProviderOperationConflict(
                    "provider operation idempotency key was already used"
                )
            approval = self.session.get(ProviderApprovalRow, existing.approval_id)
            reservation = self.session.get(ReservationRow, existing.reservation_id)
            if approval is None or reservation is None:
                raise ProviderOperationPreconditionFailed(
                    "provider operation context is unavailable"
                )
            return existing, approval, reservation, False

        reservation = self.session.get(ReservationRow, str(reservation_id))
        approval = self.session.get(ProviderApprovalRow, str(approval_id))
        if reservation is None:
            raise LookupError("reservation not found")
        if approval is None or approval.reservation_id != reservation.id:
            raise ProviderOperationPreconditionFailed(
                "approved provider operation was not found"
            )
        if approval.decision != ApprovalDecision.APPROVED.value:
            raise ProviderOperationPreconditionFailed(
                "administrator approval is required"
            )
        reserved = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.status == reservation.status,
            )
            .values(status=reservation.status)
        )
        if reserved.rowcount != 1:
            self.session.rollback()
            raise ProviderOperationPreconditionFailed(
                "reservation changed concurrently; reload and retry"
            )
        self.session.refresh(reservation)
        current_hash = provider_operation_fingerprint(
            reservation,
            approval.operation,
            approval.target_operation_id,
            approval.change_request,
            self._target_operation_snapshot(
                self.get_operation_for_reservation(
                    reservation_id, UUID(approval.target_operation_id)
                )
                if approval.target_operation_id
                else None
            ),
        )
        if current_hash != approval.reservation_snapshot_hash:
            raise ProviderOperationPreconditionFailed(
                "reservation or approved operation details have changed"
            )
        self._validate_approval_scope(
            reservation,
            ProviderOperationType(approval.operation),
            UUID(approval.target_operation_id) if approval.target_operation_id else None,
        )
        prior_operation = self.session.scalar(
            select(ProviderOperationRow).where(
                ProviderOperationRow.approval_id == approval.id
            )
        )
        if prior_operation is not None:
            raise ProviderOperationConflict(
                "this approval has already been used for an operation"
            )
        active = self.session.scalar(
            select(ProviderOperationRow.id).where(
                ProviderOperationRow.reservation_id == reservation.id,
                ProviderOperationRow.status.in_(ACTIVE_OPERATION_STATUSES),
            )
        )
        if active is not None:
            raise ProviderOperationConflict(
                "another provider operation is still active"
            )
        attempt = (
            self.session.scalar(
                select(func.max(ProviderOperationRow.attempt)).where(
                    ProviderOperationRow.reservation_id == reservation.id
                )
            )
            or 0
        ) + 1
        row = ProviderOperationRow(
            id=str(uuid4()),
            reservation_id=reservation.id,
            approval_id=approval.id,
            idempotency_key=idempotency_key,
            operation=approval.operation,
            attempt=attempt,
            status=ProviderOperationStatus.QUEUED.value,
            external_request_sent=False,
        )
        self.session.add(row)
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="provider_operation_queued",
                actor=actor,
                payload={
                    "operation_id": row.id,
                    "approval_id": approval.id,
                    "operation": row.operation,
                    "attempt": row.attempt,
                },
            )
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            existing = self.session.scalar(
                select(ProviderOperationRow).where(
                    ProviderOperationRow.idempotency_key == idempotency_key
                )
            )
            if (
                existing is not None
                and existing.reservation_id == str(reservation_id)
                and existing.approval_id == str(approval_id)
            ):
                approval = self.session.get(ProviderApprovalRow, existing.approval_id)
                reservation = self.session.get(ReservationRow, existing.reservation_id)
                if approval is None or reservation is None:
                    raise ProviderOperationPreconditionFailed(
                        "provider operation context is unavailable"
                    ) from exc
                return existing, approval, reservation, False
            raise ProviderOperationConflict(
                "provider operation conflicts with another request"
            ) from exc
        self.session.refresh(row)
        return row, approval, reservation, True

    def claim_dispatch(
        self, operation_id: UUID, actor: str
    ) -> tuple[ProviderOperationRow, bool]:
        row = self.get_operation(operation_id)
        if row is None:
            raise LookupError("provider operation not found")
        claimed = self.session.execute(
            update(ProviderOperationRow)
            .where(
                ProviderOperationRow.id == row.id,
                ProviderOperationRow.status == ProviderOperationStatus.QUEUED.value,
            )
            .values(status=ProviderOperationStatus.DISPATCHING.value)
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            row = self.get_operation(operation_id)
            if row is None:
                raise LookupError("provider operation not found")
            return row, False
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="provider_operation_dispatching",
                actor=actor,
                payload={"operation_id": row.id, "operation": row.operation},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row, True

    def record_dispatch_result(
        self,
        operation_id: UUID,
        status: ProviderOperationStatus,
        provider_status: ProviderResultStatus | None,
        provider_reference: str | None,
        reservation_number: str | None,
        summary: str | None,
        external_request_sent: bool | None,
        failure_code: str | None,
        actor: str,
    ) -> ProviderOperationRow:
        row = self.get_operation(operation_id)
        if row is None:
            raise LookupError("provider operation not found")
        if row.status != ProviderOperationStatus.DISPATCHING.value:
            raise ProviderOperationPreconditionFailed(
                "provider operation is not ready for dispatch"
            )
        changed = self.session.execute(
            update(ProviderOperationRow)
            .where(
                ProviderOperationRow.id == row.id,
                ProviderOperationRow.status == ProviderOperationStatus.DISPATCHING.value,
            )
            .values(
                status=status.value,
                provider_status=provider_status.value if provider_status else None,
                provider_reference=provider_reference,
                reservation_number=reservation_number,
                summary=summary,
                external_request_sent=external_request_sent,
                failure_code=failure_code,
                updated_at=datetime.now(timezone.utc),
            )
        )
        if changed.rowcount != 1:
            self.session.rollback()
            raise ProviderOperationPreconditionFailed(
                "provider operation changed while dispatch was in progress"
            )
        row.status = status.value
        row.provider_status = provider_status.value if provider_status else None
        row.provider_reference = provider_reference
        row.reservation_number = reservation_number
        row.summary = summary
        row.external_request_sent = external_request_sent
        row.failure_code = failure_code
        if status in {
            ProviderOperationStatus.FAILED,
            ProviderOperationStatus.PENDING_CONFIRMATION,
            ProviderOperationStatus.UNKNOWN,
        }:
            row.updated_at = datetime.now(timezone.utc)
        self._update_reservation_for_dispatch(row)
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="provider_operation_dispatched",
                actor=actor,
                payload={
                    "operation_id": row.id,
                    "operation": row.operation,
                    "status": row.status,
                    "external_request_sent": row.external_request_sent,
                    "failure_code": row.failure_code,
                },
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row

    def record_provider_result(
        self,
        operation_id: UUID,
        provider_status: ProviderResultStatus,
        provider_reference: str | None,
        reservation_number: str | None,
        summary: str | None,
        actor: str,
    ) -> ProviderOperationRow:
        row = self.get_operation(operation_id)
        if row is None:
            raise LookupError("provider operation not found")
        if row.status not in {
            ProviderOperationStatus.NOT_CONNECTED.value,
            ProviderOperationStatus.DISPATCHING.value,
            ProviderOperationStatus.SUBMITTED.value,
            ProviderOperationStatus.UNKNOWN.value,
            ProviderOperationStatus.PENDING_CONFIRMATION.value,
        }:
            raise ProviderOperationPreconditionFailed(
                "provider operation is not awaiting a result"
            )
        status = self._classify_provider_result(
            ProviderOperationType(row.operation), provider_status
        )
        changed = self.session.execute(
            update(ProviderOperationRow)
            .where(
                ProviderOperationRow.id == row.id,
                ProviderOperationRow.status == row.status,
            )
            .values(
                status=status.value,
                provider_status=provider_status.value,
                provider_reference=provider_reference or row.provider_reference,
                reservation_number=reservation_number or row.reservation_number,
                summary=summary,
                failure_code=(
                    "provider_reported_failure"
                    if status == ProviderOperationStatus.FAILED
                    else None
                ),
                updated_at=datetime.now(timezone.utc),
            )
        )
        if changed.rowcount != 1:
            self.session.rollback()
            raise ProviderOperationPreconditionFailed(
                "provider operation changed while the result was being recorded"
            )
        row.provider_status = provider_status.value
        row.provider_reference = provider_reference or row.provider_reference
        row.reservation_number = reservation_number or row.reservation_number
        row.summary = summary
        row.status = status.value
        row.failure_code = (
            "provider_reported_failure"
            if status == ProviderOperationStatus.FAILED
            else None
        )
        self._update_reservation_for_dispatch(row)
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type="provider_result_recorded",
                actor=actor,
                payload={
                    "operation_id": row.id,
                    "operation": row.operation,
                    "provider_status": provider_status.value,
                    "operation_status": row.status,
                    "reservation_number_present": bool(row.reservation_number),
                },
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row

    def attach_evidence(
        self, operation_id: UUID, evidence: ConfirmationEvidence, actor: str
    ) -> ProviderOperationRow:
        row = self.get_operation(operation_id)
        if row is None:
            raise LookupError("provider operation not found")
        evidence_data = evidence.model_dump(mode="json")
        evidence_data["provider_operation_id"] = row.id
        if row.status == ProviderOperationStatus.COMPLETED.value:
            existing_evidence = row.evidence or {}
            if existing_evidence.get("evidence_hash") == evidence.evidence_hash:
                return row
            raise ProviderOperationPreconditionFailed(
                "provider operation already has different evidence"
            )
        if row.status != ProviderOperationStatus.PENDING_CONFIRMATION.value:
            raise ProviderOperationPreconditionFailed(
                "provider operation is not awaiting evidence"
            )
        reservation = self.session.get(ReservationRow, row.reservation_id)
        if reservation is None:
            raise LookupError("reservation not found")
        operation = ProviderOperationType(row.operation)
        old_status = reservation.status
        if operation == ProviderOperationType.SUBMIT:
            accepted = [
                ReservationStatus.SUBMITTED.value,
                ReservationStatus.PENDING_CONFIRMATION.value,
                ReservationStatus.UNKNOWN.value,
            ]
            changed = self.session.execute(
                update(ReservationRow)
                .where(
                    ReservationRow.id == reservation.id,
                    ReservationRow.status.in_(accepted),
                )
                .values(
                    status=ReservationStatus.CONFIRMED.value,
                    confirmation_evidence=evidence_data,
                )
            )
            if changed.rowcount != 1:
                self.session.rollback()
                raise ProviderOperationPreconditionFailed(
                    "reservation is not awaiting confirmation evidence"
                )
            new_status = ReservationStatus.CONFIRMED.value
            event_type = "confirmation_evidence_added"
        elif operation == ProviderOperationType.CANCEL:
            if row.provider_status != ProviderResultStatus.CANCELLED.value:
                raise ProviderOperationPreconditionFailed(
                    "provider has not confirmed the cancellation"
                )
            changed = self.session.execute(
                update(ReservationRow)
                .where(
                    ReservationRow.id == reservation.id,
                    ReservationRow.status == ReservationStatus.CANCEL_REQUESTED.value,
                )
                .values(
                    status=ReservationStatus.CANCELLED.value,
                    cancellation_evidence=evidence_data,
                )
            )
            if changed.rowcount != 1:
                self.session.rollback()
                raise ProviderOperationPreconditionFailed(
                    "reservation is not awaiting cancellation evidence"
                )
            new_status = ReservationStatus.CANCELLED.value
            event_type = "cancellation_evidence_added"
        else:
            changed = self.session.execute(
                update(ReservationRow)
                .where(
                    ReservationRow.id == reservation.id,
                    ReservationRow.status == ReservationStatus.CONFIRMED.value,
                )
                .values(updated_at=datetime.now(timezone.utc))
            )
            if changed.rowcount != 1:
                self.session.rollback()
                raise ProviderOperationPreconditionFailed(
                    "reservation is not confirmed for a change operation"
                )
            new_status = ReservationStatus.CONFIRMED.value
            event_type = "provider_change_evidence_added"
        operation_claim = self.session.execute(
            update(ProviderOperationRow)
            .where(
                ProviderOperationRow.id == row.id,
                ProviderOperationRow.status
                == ProviderOperationStatus.PENDING_CONFIRMATION.value,
            )
            .values(
                status=ProviderOperationStatus.COMPLETED.value,
                evidence=evidence_data,
                updated_at=datetime.now(timezone.utc),
            )
        )
        if operation_claim.rowcount != 1:
            self.session.rollback()
            refreshed = self.get_operation(operation_id)
            if (
                refreshed is not None
                and refreshed.status == ProviderOperationStatus.COMPLETED.value
                and (refreshed.evidence or {}).get("evidence_hash")
                == evidence.evidence_hash
            ):
                return refreshed
            raise ProviderOperationPreconditionFailed(
                "provider operation changed while evidence was being recorded"
            )
        row.evidence = evidence_data
        row.status = ProviderOperationStatus.COMPLETED.value
        row.updated_at = datetime.now(timezone.utc)
        reservation.status = new_status
        if operation == ProviderOperationType.SUBMIT:
            reservation.confirmation_evidence = evidence_data
        elif operation == ProviderOperationType.CANCEL:
            reservation.cancellation_evidence = evidence_data
        self.session.add(
            ReservationEventRow(
                reservation_id=row.reservation_id,
                event_type=event_type,
                actor=actor,
                payload={
                    "operation_id": row.id,
                    "operation": row.operation,
                    "evidence_hash": evidence.evidence_hash,
                    "from": old_status,
                    "to": new_status,
                },
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return row

    def _validate_submit_approval(
        self, reservation: ReservationRow, decision: ApprovalDecision
    ) -> None:
        status = ReservationStatus(reservation.status)
        if status == ReservationStatus.AWAITING_ADMIN:
            return
        if status == ReservationStatus.FAILED and decision == ApprovalDecision.APPROVED:
            previous = self.latest_submit(reservation.id)
            if previous is not None and previous.status == ProviderOperationStatus.FAILED.value:
                return
        raise ProviderOperationPreconditionFailed(
            "reservation is not awaiting provider submission approval"
        )

    def _validate_followup_approval(
        self,
        reservation: ReservationRow,
        operation: ProviderOperationType,
        target_operation_id: UUID | None,
        decision: ApprovalDecision,
    ) -> None:
        expected_status = (
            ReservationStatus.CANCEL_REQUESTED
            if operation == ProviderOperationType.CANCEL
            else ReservationStatus.CONFIRMED
        )
        if ReservationStatus(reservation.status) != expected_status:
            raise ProviderOperationPreconditionFailed(
                "reservation is not in a state that permits this operation"
            )
        if target_operation_id is None:
            raise ProviderOperationPreconditionFailed(
                "a prior provider reservation is required"
            )
        target = self.get_operation_for_reservation(
            UUID(reservation.id), target_operation_id
        )
        if (
            target is None
            or target.operation != ProviderOperationType.SUBMIT.value
            or target.status
            not in {
                ProviderOperationStatus.PENDING_CONFIRMATION.value,
                ProviderOperationStatus.COMPLETED.value,
            }
            or not (
                target.provider_reference
                or target.reservation_number
                or (target.evidence or {}).get("reference")
            )
        ):
            raise ProviderOperationPreconditionFailed(
                "the target provider reservation is unavailable"
            )
        if decision == ApprovalDecision.REJECTED:
            return

    def _validate_approval_scope(
        self,
        reservation: ReservationRow,
        operation: ProviderOperationType,
        target_operation_id: UUID | None,
    ) -> None:
        if operation == ProviderOperationType.SUBMIT:
            status = ReservationStatus(reservation.status)
            if status == ReservationStatus.AWAITING_ADMIN:
                return
            if status == ReservationStatus.FAILED:
                previous = self.latest_submit(reservation.id)
                if previous is not None and previous.status == ProviderOperationStatus.FAILED.value:
                    return
            raise ProviderOperationPreconditionFailed(
                "reservation is not eligible for provider submission"
            )
        self._validate_followup_approval(
            reservation, operation, target_operation_id, ApprovalDecision.APPROVED
        )

    def _update_reservation_for_dispatch(self, operation: ProviderOperationRow) -> None:
        if operation.operation != ProviderOperationType.SUBMIT.value:
            return
        reservation = self.session.scalar(
            select(ReservationRow)
            .where(ReservationRow.id == operation.reservation_id)
            .execution_options(populate_existing=True)
        )
        if reservation is None:
            raise LookupError("reservation not found")
        target_status = {
            ProviderOperationStatus.SUBMITTED.value: ReservationStatus.SUBMITTED,
            ProviderOperationStatus.PENDING_CONFIRMATION.value: (
                ReservationStatus.PENDING_CONFIRMATION
            ),
            ProviderOperationStatus.FAILED.value: ReservationStatus.FAILED,
            ProviderOperationStatus.UNKNOWN.value: ReservationStatus.UNKNOWN,
        }.get(operation.status)
        if target_status is None:
            return
        current_status = ReservationStatus(reservation.status)
        if current_status == target_status:
            return
        sequence = self._reservation_status_sequence(current_status, target_status)
        previous = current_status
        for next_status in sequence:
            if next_status != previous and not (
                previous == ReservationStatus.FAILED
                and next_status == ReservationStatus.AWAITING_ADMIN
            ):
                if not can_transition(previous, next_status):
                    self.session.rollback()
                    raise ProviderOperationPreconditionFailed(
                        "provider result cannot be applied to the current reservation state"
                    )
            changed = self.session.execute(
                update(ReservationRow)
                .where(
                    ReservationRow.id == reservation.id,
                    ReservationRow.status == previous.value,
                )
                .values(status=next_status.value)
            )
            if changed.rowcount != 1:
                self.session.rollback()
                raise ProviderOperationPreconditionFailed(
                    "reservation changed while the provider result was being recorded"
                )
            self.session.add(
                ReservationEventRow(
                    reservation_id=reservation.id,
                    event_type="provider_reservation_status_changed",
                    actor="provider",
                    payload={
                        "operation_id": operation.id,
                        "from": previous.value,
                        "to": next_status.value,
                    },
                )
            )
            previous = next_status
        reservation.status = target_status.value

    @staticmethod
    def _reservation_status_sequence(
        current: ReservationStatus, target: ReservationStatus
    ) -> list[ReservationStatus]:
        if current == ReservationStatus.FAILED:
            start = [ReservationStatus.AWAITING_ADMIN]
        else:
            start = []
        current_after_retry = start[-1] if start else current
        if (
            target == ReservationStatus.UNKNOWN
            and current_after_retry == ReservationStatus.AWAITING_ADMIN
        ):
            return [*start, ReservationStatus.SUBMITTED, target]
        if (
            target == ReservationStatus.PENDING_CONFIRMATION
            and current_after_retry == ReservationStatus.AWAITING_ADMIN
        ):
            return [*start, ReservationStatus.SUBMITTED, target]
        return [*start, target]

    @staticmethod
    def _classify_provider_result(
        operation: ProviderOperationType,
        status: ProviderResultStatus,
    ) -> ProviderOperationStatus:
        if status == ProviderResultStatus.FAILED:
            return ProviderOperationStatus.FAILED
        if status == ProviderResultStatus.UNKNOWN:
            return ProviderOperationStatus.UNKNOWN
        if status == ProviderResultStatus.PENDING:
            return ProviderOperationStatus.PENDING_CONFIRMATION
        if status == ProviderResultStatus.CANCELLED:
            return (
                ProviderOperationStatus.PENDING_CONFIRMATION
                if operation == ProviderOperationType.CANCEL
                else ProviderOperationStatus.UNKNOWN
            )
        return ProviderOperationStatus.PENDING_CONFIRMATION

    @staticmethod
    def _operation_supported(adapter, operation: ProviderOperationType) -> bool:
        capability_name = {
            ProviderOperationType.SUBMIT: "submit",
            ProviderOperationType.CHANGE: "change",
            ProviderOperationType.CANCEL: "cancel",
        }[operation]
        return bool(getattr(adapter.capabilities, capability_name, False))

    @staticmethod
    def _target_operation_snapshot(
        operation: ProviderOperationRow | None,
    ) -> dict[str, str | None] | None:
        if operation is None:
            return None
        evidence = operation.evidence or {}
        return {
            "id": operation.id,
            "operation": operation.operation,
            "status": operation.status,
            "provider_reference": operation.provider_reference,
            "reservation_number": operation.reservation_number,
            "evidence_reference": evidence.get("reference"),
        }
