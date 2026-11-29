from __future__ import annotations

from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from ...domain.models import (
    ConfirmationEvidence,
    ProviderOperationApprovalRequest,
    ProviderOperationRecord,
    ProviderOperationStartRequest,
    ProviderOperationStatus,
    ProviderOperationType,
    ProviderResultStatus,
    ReservationType,
)
from ...persistence.models import ProviderOperationRow
from ...persistence.provider_repository import (
    ProviderOperationRepository,
    to_provider_operation_record,
)
from ...providers.adapters import (
    AdapterOperation,
    AdapterResult,
    IntegrationState,
    get_adapter,
)


class ProviderOperationService:
    def __init__(self, session: Session):
        self.repository = ProviderOperationRepository(session)

    def approve(
        self,
        reservation_id: UUID,
        request: ProviderOperationApprovalRequest,
        actor: str,
    ) -> dict[str, object]:
        approval, created = self.repository.approve(
            reservation_id=reservation_id,
            operation=request.operation,
            decision=request.decision,
            idempotency_key=request.idempotency_key,
            actor=actor,
            target_operation_id=request.target_operation_id,
            change_request=request.change_request,
        )
        return {
            "approval_id": approval.id,
            "reservation_id": approval.reservation_id,
            "operation": approval.operation,
            "decision": approval.decision,
            "created": created,
        }

    async def start(
        self,
        reservation_id: UUID,
        request: ProviderOperationStartRequest,
        actor: str,
    ) -> ProviderOperationRecord:
        row, approval, reservation, created = self.repository.start_operation(
            reservation_id,
            request.approval_id,
            request.idempotency_key,
            actor,
        )
        if not created:
            return to_provider_operation_record(row)
        row, claimed = self.repository.claim_dispatch(UUID(row.id), actor)
        if not claimed:
            return to_provider_operation_record(row)

        try:
            reservation_type = ReservationType(reservation.reservation_type)
            adapter = get_adapter(reservation_type)
        except (ValueError, LookupError) as exc:
            row = self.repository.record_dispatch_result(
                UUID(row.id),
                ProviderOperationStatus.NOT_CONNECTED,
                None,
                None,
                None,
                None,
                False,
                "provider_not_connected",
                actor,
            )
            return to_provider_operation_record(row)

        operation = ProviderOperationType(approval.operation)
        capability_name = operation.value
        if not bool(getattr(adapter.capabilities, capability_name, False)):
            row = self.repository.record_dispatch_result(
                UUID(row.id),
                ProviderOperationStatus.NOT_CONNECTED,
                None,
                None,
                None,
                None,
                False,
                "provider_not_connected",
                actor,
            )
            return to_provider_operation_record(row)

        details = (
            reservation.reservation_details
            or reservation.booking_request
            or reservation.rail_request
            or reservation.details
        )
        target = (
            self.repository.get_operation_for_reservation(
                reservation_id, UUID(approval.target_operation_id)
            )
            if approval.target_operation_id
            else None
        )
        reference = None
        if target is not None:
            reference = (
                target.provider_reference
                or target.reservation_number
                or (target.evidence or {}).get("reference")
            )

        try:
            if operation == ProviderOperationType.SUBMIT:
                result = await adapter.submit(details, idempotency_key=row.idempotency_key)
            elif operation == ProviderOperationType.CHANGE:
                if not reference:
                    return self._record_not_connected(row, actor, "provider_reference_missing")
                result = await adapter.change(
                    reference,
                    approval.change_request,
                    idempotency_key=row.idempotency_key,
                )
            else:
                if not reference:
                    return self._record_not_connected(row, actor, "provider_reference_missing")
                result = await adapter.cancel(
                    reference, idempotency_key=row.idempotency_key
                )
        except (httpx.HTTPError, TimeoutError, OSError, ValueError):
            return self._record_unknown(row, actor, "provider_outcome_unknown")

        return self._record_adapter_result(row, result, operation, reservation_type, actor)

    def get(
        self, reservation_id: UUID, operation_id: UUID
    ) -> ProviderOperationRecord | None:
        row = self.repository.get_operation_for_reservation(
            reservation_id, operation_id
        )
        return to_provider_operation_record(row) if row is not None else None

    def list(self, reservation_id: UUID) -> list[ProviderOperationRecord]:
        return [
            to_provider_operation_record(row)
            for row in self.repository.list_operations(reservation_id)
        ]

    def record_result(
        self,
        reservation_id: UUID,
        operation_id: UUID,
        status: ProviderResultStatus,
        provider_reference: str | None,
        reservation_number: str | None,
        summary: str | None,
        actor: str,
    ) -> ProviderOperationRecord:
        row = self.repository.get_operation_for_reservation(
            reservation_id, operation_id
        )
        if row is None:
            raise LookupError("provider operation not found")
        updated = self.repository.record_provider_result(
            operation_id,
            status,
            provider_reference,
            reservation_number,
            summary,
            actor,
        )
        return to_provider_operation_record(updated)

    def attach_evidence(
        self,
        reservation_id: UUID,
        operation_id: UUID,
        evidence: ConfirmationEvidence,
        actor: str,
    ) -> ProviderOperationRecord:
        row = self.repository.get_operation_for_reservation(
            reservation_id, operation_id
        )
        if row is None:
            raise LookupError("provider operation not found")
        return to_provider_operation_record(
            self.repository.attach_evidence(operation_id, evidence, actor)
        )

    def _record_adapter_result(
        self,
        row: ProviderOperationRow,
        result: AdapterResult,
        operation: ProviderOperationType,
        reservation_type: ReservationType,
        actor: str,
    ) -> ProviderOperationRecord:
        if result.operation != AdapterOperation(operation.value) or result.reservation_type != reservation_type:
            return self._record_unknown(row, actor, "invalid_adapter_response")
        if not result.supported:
            if result.external_request_sent is True:
                return self._record_unknown(row, actor, "invalid_adapter_response")
            return self._record_not_connected(row, actor, "provider_not_connected")
        if result.integration_state == IntegrationState.MOCK:
            if result.external_request_sent is True:
                return self._record_unknown(row, actor, "invalid_adapter_response")
            return self._record_not_connected(row, actor, "mock_result_not_executable")
        if result.integration_state != IntegrationState.LIVE:
            if result.external_request_sent is True:
                return self._record_unknown(row, actor, "invalid_adapter_response")
            return self._record_not_connected(row, actor, "provider_not_connected")
        if result.external_request_sent is not True:
            return self._record_unknown(
                row,
                actor,
                "external_request_not_confirmed",
                result.external_request_sent,
            )

        provider_status = self._provider_status(operation, result.data)
        if provider_status == ProviderResultStatus.UNKNOWN:
            return self._record_unknown(
                row, actor, "provider_status_unknown", external_request_sent=True
            )
        operation_status = self._operation_status(operation, provider_status)
        provider_reference = self._safe_text(result.data.get("provider_reference"), 240)
        reservation_number = self._safe_text(result.data.get("reservation_number"), 120)
        summary = self._safe_text(result.data.get("summary"), 1000)
        updated = self.repository.record_dispatch_result(
            UUID(row.id),
            operation_status,
            provider_status,
            provider_reference,
            reservation_number,
            summary,
            True,
            (
                "provider_reported_failure"
                if operation_status == ProviderOperationStatus.FAILED
                else None
            ),
            actor,
        )
        return to_provider_operation_record(updated)

    def _record_not_connected(
        self, row: ProviderOperationRow, actor: str, failure_code: str
    ) -> ProviderOperationRecord:
        updated = self.repository.record_dispatch_result(
            UUID(row.id),
            ProviderOperationStatus.NOT_CONNECTED,
            None,
            None,
            None,
            None,
            False,
            failure_code,
            actor,
        )
        return to_provider_operation_record(updated)

    def _record_unknown(
        self,
        row: ProviderOperationRow,
        actor: str,
        failure_code: str,
        external_request_sent: bool | None = None,
    ) -> ProviderOperationRecord:
        updated = self.repository.record_dispatch_result(
            UUID(row.id),
            ProviderOperationStatus.UNKNOWN,
            ProviderResultStatus.UNKNOWN,
            None,
            None,
            None,
            external_request_sent,
            failure_code,
            actor,
        )
        return to_provider_operation_record(updated)

    @staticmethod
    def _provider_status(
        operation: ProviderOperationType, data: dict
    ) -> ProviderResultStatus:
        raw_status = data.get("status", data.get("reservation_status"))
        if not isinstance(raw_status, str):
            return ProviderResultStatus.UNKNOWN
        status = raw_status.strip().casefold()
        if status in {"pending", "accepted", "submitted", "processing"}:
            return ProviderResultStatus.PENDING
        if operation == ProviderOperationType.CANCEL:
            if status in {"cancelled", "canceled"}:
                return ProviderResultStatus.CANCELLED
        elif status in {"confirmed", "booked", "ticketed", "changed", "updated"}:
            return ProviderResultStatus.CONFIRMED
        if status in {"failed", "rejected", "unavailable"}:
            return ProviderResultStatus.FAILED
        return ProviderResultStatus.UNKNOWN

    @staticmethod
    def _operation_status(
        operation: ProviderOperationType, status: ProviderResultStatus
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
    def _safe_text(value: object, max_length: int) -> str | None:
        if not isinstance(value, str):
            return None
        value = value.strip()
        return value[:max_length] or None
