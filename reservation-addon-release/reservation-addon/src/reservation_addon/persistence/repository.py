from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..domain.models import (
    BusinessEntityCreate,
    BusinessEntityRecord,
    CallPlanCreate,
    CallPlanRecord,
    CallApprovalStatus,
    ConfirmationEvidence,
    HotelReservationRequest,
    ReservationCreate,
    ReservationUpdate,
    ReservationRecord,
    ReservationStatus,
    ProviderOperationStatus,
    ReservationType,
    RailReservationDetails,
)
from ..domain.snapshots import reservation_request_fingerprint
from .models import (
    BusinessEntityRow,
    PhoneApprovalRow,
    PhoneApprovalHistoryRow,
    PhoneCallPlanEventRow,
    PhoneCallPlanRow,
    PhoneCallRow,
    ProviderOperationRow,
    ReservationEventRow,
    ReservationRow,
)


def to_record(row: ReservationRow) -> ReservationRecord:
    return ReservationRecord(
        id=UUID(row.id),
        reservation_id=UUID(row.id),
        owner_id=row.owner_id,
        kind=row.kind,
        reservation_type=row.reservation_type,
        provider=row.provider,
        user_request=row.user_request,
        reservation_details=(
            row.reservation_details if row.reservation_details is not None else row.details
        ),
        rail_request=row.rail_request,
        business_type=row.business_type,
        entity_id=UUID(row.entity_id) if row.entity_id else None,
        hotel_request=row.booking_request,
        phone_approval_status=row.phone_approval_status,
        approval_status=row.phone_approval_status,
        status=row.status,
        reservation_status=row.status,
        details=row.details,
        confirmation_evidence=row.confirmation_evidence,
        cancellation_evidence=row.cancellation_evidence,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class ReservationRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        payload: ReservationCreate,
        actor: str = "user",
        owner_id: str | None = None,
    ) -> ReservationRecord:
        existing = None
        if payload.idempotency_key:
            existing = self.session.scalar(
                select(ReservationRow).where(
                    ReservationRow.idempotency_key == payload.idempotency_key
                )
            )
            if existing:
                if self._same_request(existing, payload, owner_id):
                    return to_record(existing)
                raise ValueError("idempotency_key was already used for a different request")
        row = ReservationRow(
            id=str(uuid4()),
            owner_id=owner_id,
            kind=payload.kind.value,
            reservation_type=payload.reservation_type.value,
            provider=payload.provider,
            user_request=payload.user_request,
            reservation_details=payload.reservation_details,
            rail_request=payload.rail_request.model_dump(mode="json") if payload.rail_request else None,
            business_type=payload.business_type.value,
            entity_id=str(payload.entity_id) if payload.entity_id else None,
            booking_request=payload.hotel_request.model_dump(mode="json") if payload.hotel_request else None,
            details=payload.details,
            idempotency_key=payload.idempotency_key,
        )
        self.session.add(row)
        self.session.flush()
        self.session.add(
            ReservationEventRow(
                reservation_id=row.id,
                event_type="created",
                actor=actor,
                payload={"kind": row.kind, "provider": row.provider},
            )
        )
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            if payload.idempotency_key:
                existing = self.session.scalar(
                    select(ReservationRow).where(
                        ReservationRow.idempotency_key == payload.idempotency_key
                    )
                )
                if existing and self._same_request(existing, payload, owner_id):
                    return to_record(existing)
                if existing:
                    raise ValueError("idempotency_key was already used for a different request")
            raise
        self.session.refresh(row)
        return to_record(row)

    @staticmethod
    def _same_request(
        row: ReservationRow, payload: ReservationCreate, owner_id: str | None
    ) -> bool:
        return (
            row.owner_id == owner_id
            and row.kind == payload.kind.value
            and row.reservation_type == payload.reservation_type.value
            and row.provider == payload.provider
            and row.user_request == payload.user_request
            and row.reservation_details == payload.reservation_details
            and row.rail_request
            == (payload.rail_request.model_dump(mode="json") if payload.rail_request else None)
            and row.business_type == payload.business_type.value
            and row.entity_id == (str(payload.entity_id) if payload.entity_id else None)
            and row.booking_request
            == (payload.hotel_request.model_dump(mode="json") if payload.hotel_request else None)
            and row.details == payload.details
        )

    def get(
        self, reservation_id: UUID, owner_id: str | None = None
    ) -> ReservationRow | None:
        query = select(ReservationRow).where(ReservationRow.id == str(reservation_id))
        if owner_id is not None:
            query = query.where(ReservationRow.owner_id == owner_id)
        return self.session.scalar(query)

    def list(
        self,
        reservation_type: ReservationType | None = None,
        status: ReservationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
        owner_id: str | None = None,
    ) -> list[ReservationRecord]:
        query = select(ReservationRow).order_by(ReservationRow.created_at.desc())
        if owner_id is not None:
            query = query.where(ReservationRow.owner_id == owner_id)
        if reservation_type is not None:
            query = query.where(ReservationRow.reservation_type == reservation_type.value)
        if status is not None:
            query = query.where(ReservationRow.status == status.value)
        rows = self.session.scalars(query.limit(limit).offset(offset)).all()
        return [to_record(row) for row in rows]

    def update(
        self,
        row: ReservationRow,
        payload: ReservationUpdate,
        actor: str,
        owner_id: str | None = None,
    ) -> ReservationRecord:
        if row.status != ReservationStatus.DRAFT.value:
            raise ValueError("only draft reservations can be edited")
        updates: dict[str, object] = {}
        fields = payload.model_dump(exclude_unset=True)
        if "user_request" in fields:
            updates["user_request"] = fields["user_request"]
        if "reservation_details" in fields:
            details = fields["reservation_details"]
            if row.reservation_type == ReservationType.HOTEL.value:
                request = HotelReservationRequest.model_validate(details)
                canonical = request.model_dump(mode="json")
                if row.entity_id:
                    entity = self.session.get(BusinessEntityRow, row.entity_id)
                    if entity is None or (
                        request.hotel_name.casefold() != entity.name.casefold()
                        or request.phone_number != entity.phone_number
                    ):
                        raise ValueError("hotel request does not match its selected business")
                updates["provider"] = request.hotel_name
                updates["booking_request"] = canonical
                updates["reservation_details"] = canonical
                updates["details"] = canonical
            elif row.reservation_type in {
                ReservationType.RAIL_KORAIL.value,
                ReservationType.RAIL_SRT.value,
            }:
                request = RailReservationDetails.model_validate(details)
                canonical = request.model_dump(mode="json")
                updates["rail_request"] = canonical
                updates["reservation_details"] = canonical
                updates["details"] = canonical
            else:
                updates["reservation_details"] = details
                updates["details"] = details
        audit_changes = {}
        for field, new_value in fields.items():
            if field == "reservation_details" and row.reservation_type == ReservationType.HOTEL.value:
                new_value = updates["reservation_details"]
            elif field == "reservation_details" and row.reservation_type in {
                ReservationType.RAIL_KORAIL.value,
                ReservationType.RAIL_SRT.value,
            }:
                new_value = updates["reservation_details"]
            audit_changes[field] = {"from": getattr(row, field), "to": new_value}
        result_query = update(ReservationRow).where(
            ReservationRow.id == row.id,
            ReservationRow.status == ReservationStatus.DRAFT.value,
        )
        if owner_id is not None:
            result_query = result_query.where(ReservationRow.owner_id == owner_id)
        result = self.session.execute(result_query.values(**updates))
        if result.rowcount != 1:
            self.session.rollback()
            raise ValueError("reservation changed or is not owned by this user")
        self.session.add(
            ReservationEventRow(
                reservation_id=row.id,
                event_type="reservation_updated",
                actor=actor,
                payload={"fields": sorted(fields), "changes": audit_changes},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return to_record(row)

    def transition(
        self,
        row: ReservationRow,
        status: ReservationStatus,
        actor: str,
        note: str | None,
    ) -> ReservationRecord:
        old = row.status
        reserved = self.session.execute(
            update(ReservationRow)
            .where(ReservationRow.id == row.id, ReservationRow.status == old)
            .values(status=old)
        )
        if reserved.rowcount != 1:
            self.session.rollback()
            raise ValueError("reservation status changed concurrently; reload and retry")
        active_operation = self.session.scalar(
            select(ProviderOperationRow.id).where(
                ProviderOperationRow.reservation_id == row.id,
                ProviderOperationRow.status.in_(
                    {
                        ProviderOperationStatus.QUEUED.value,
                        ProviderOperationStatus.DISPATCHING.value,
                        ProviderOperationStatus.SUBMITTED.value,
                        ProviderOperationStatus.PENDING_CONFIRMATION.value,
                        ProviderOperationStatus.UNKNOWN.value,
                    }
                ),
            )
        )
        if active_operation is not None:
            self.session.rollback()
            raise ValueError("a provider operation is still awaiting a result")
        result = self.session.execute(
            update(ReservationRow)
            .where(ReservationRow.id == row.id, ReservationRow.status == old)
            .values(status=status.value)
        )
        if result.rowcount != 1:
            self.session.rollback()
            raise ValueError("reservation status changed concurrently; reload and retry")
        self.session.add(
            ReservationEventRow(
                reservation_id=row.id,
                event_type="status_changed",
                actor=actor,
                note=note,
                payload={"from": old, "to": status.value},
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return to_record(row)

    def add_confirmation_evidence(
        self, row: ReservationRow, evidence: ConfirmationEvidence, actor: str
    ) -> ReservationRecord:
        data = evidence.model_dump(mode="json")
        old_status = row.status
        reserved = self.session.execute(
            update(ReservationRow)
            .where(ReservationRow.id == row.id, ReservationRow.status == old_status)
            .values(status=old_status)
        )
        if reserved.rowcount != 1:
            self.session.rollback()
            raise ValueError("reservation status changed concurrently; reload and retry")
        active_operation = self.session.scalar(
            select(ProviderOperationRow.id).where(
                ProviderOperationRow.reservation_id == row.id,
                ProviderOperationRow.status.in_(
                    {
                        ProviderOperationStatus.QUEUED.value,
                        ProviderOperationStatus.DISPATCHING.value,
                        ProviderOperationStatus.SUBMITTED.value,
                        ProviderOperationStatus.PENDING_CONFIRMATION.value,
                        ProviderOperationStatus.UNKNOWN.value,
                    }
                ),
            )
        )
        if active_operation is not None:
            self.session.rollback()
            raise ValueError(
                "provider operation evidence must be attached to its operation"
            )
        new_status = (
            ReservationStatus.CANCELLED
            if old_status == ReservationStatus.CANCEL_REQUESTED.value
            else ReservationStatus.CONFIRMED
        )
        evidence_column = (
            ReservationRow.cancellation_evidence
            if new_status == ReservationStatus.CANCELLED
            else ReservationRow.confirmation_evidence
        )
        valid_statuses = (
            [ReservationStatus.CANCEL_REQUESTED.value]
            if new_status == ReservationStatus.CANCELLED
            else [
                ReservationStatus.SUBMITTED.value,
                ReservationStatus.PENDING_CONFIRMATION.value,
                ReservationStatus.UNKNOWN.value,
            ]
        )
        result = self.session.execute(
            update(ReservationRow)
            .where(ReservationRow.id == row.id, ReservationRow.status.in_(valid_statuses))
            .values({"status": new_status.value, evidence_column.key: data})
        )
        if result.rowcount != 1:
            self.session.rollback()
            raise ValueError("reservation status changed concurrently; reload and retry")
        self.session.add(
            ReservationEventRow(
                reservation_id=row.id,
                event_type=(
                    "cancellation_evidence_added"
                    if new_status == ReservationStatus.CANCELLED
                    else "confirmation_evidence_added"
                ),
                actor=actor,
                payload={
                    "source": evidence.source,
                    "evidence_hash": evidence.evidence_hash,
                    "from": old_status,
                    "to": new_status.value,
                },
            )
        )
        self.session.commit()
        self.session.refresh(row)
        return to_record(row)


def to_business_record(row: BusinessEntityRow) -> BusinessEntityRecord:
    return BusinessEntityRecord(
        id=UUID(row.id),
        name=row.name,
        phone_number=row.phone_number,
        address_or_region=row.address_or_region,
        business_type=row.business_type,
        phone_source_type=row.phone_source_type,
        phone_source=row.phone_source,
        search_source_url=row.search_source_url,
        searched_at=row.searched_at,
        admin_verified=row.admin_verified,
        created_at=row.created_at,
    )


def to_call_plan_record(plan: PhoneCallPlanRow, reservation: ReservationRow) -> CallPlanRecord:
    return CallPlanRecord(
        id=UUID(plan.id),
        entity_id=UUID(plan.entity_id),
        reservation_id=UUID(plan.reservation_id),
        business_name=plan.entity.name,
        phone_number=plan.entity.phone_number,
        reservation_inquiry=plan.reservation_inquiry,
        call_script=plan.call_script,
        questions=plan.questions,
        price_and_condition_limits=plan.price_and_condition_limits,
        accept_alternatives=plan.accept_alternatives,
        language=plan.language,
        status=reservation.phone_approval_status,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def phone_approval_history(session: Session, call_plan_id: str):
    current = session.scalar(
        select(PhoneApprovalRow).where(PhoneApprovalRow.call_plan_id == call_plan_id)
    )
    history = list(
        session.scalars(
            select(PhoneApprovalHistoryRow)
            .where(PhoneApprovalHistoryRow.call_plan_id == call_plan_id)
            .order_by(PhoneApprovalHistoryRow.decided_at, PhoneApprovalHistoryRow.id)
        ).all()
    )
    records = ([current] if current is not None else []) + history
    return sorted(
        records,
        key=lambda record: (
            record.decided_at.replace(tzinfo=timezone.utc)
            if record.decided_at.tzinfo is None
            else record.decided_at
        ),
    )


def latest_phone_approval(session: Session, call_plan_id: str):
    records = phone_approval_history(session, call_plan_id)
    return records[-1] if records else None


def phone_approval_expired(approval, max_age_seconds: int) -> bool:
    decided_at = approval.decided_at
    if decided_at.tzinfo is None:
        decided_at = decided_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - decided_at > timedelta(seconds=max_age_seconds)


class BusinessRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(self, payload: BusinessEntityCreate) -> BusinessEntityRecord:
        row = BusinessEntityRow(
            name=payload.name.strip(),
            phone_number=payload.phone_number,
            address_or_region=payload.address_or_region.strip(),
            business_type=payload.business_type.value,
            phone_source_type=payload.phone_source_type.value,
            phone_source=payload.phone_source.strip() if payload.phone_source else None,
            search_source_url=str(payload.search_source_url) if payload.search_source_url else None,
            searched_at=payload.searched_at,
            admin_verified=payload.admin_verified,
        )
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return to_business_record(row)

    def get(self, entity_id: UUID) -> BusinessEntityRow | None:
        return self.session.get(BusinessEntityRow, str(entity_id))

    def list(self) -> list[BusinessEntityRecord]:
        rows = self.session.scalars(select(BusinessEntityRow).order_by(BusinessEntityRow.name)).all()
        return [to_business_record(row) for row in rows]

    def set_verified(self, row: BusinessEntityRow, verified: bool) -> BusinessEntityRecord:
        row.admin_verified = verified
        self.session.commit()
        self.session.refresh(row)
        return to_business_record(row)


class PhoneCallRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_plan(self, payload: CallPlanCreate, admin_actor: str) -> CallPlanRecord:
        reservation = self.session.get(ReservationRow, str(payload.reservation_id))
        entity = self.session.get(BusinessEntityRow, str(payload.entity_id))
        if reservation is None:
            raise LookupError("reservation not found")
        if entity is None:
            raise LookupError("business entity not found")
        if reservation.status in {
            ReservationStatus.CANCEL_REQUESTED.value,
            ReservationStatus.CANCELLED.value,
            ReservationStatus.FAILED.value,
        }:
            raise ValueError(
                "phone call plans are not available for cancelled or failed reservations"
            )
        if reservation.phone_approval_status != "not_requested":
            raise ValueError("a phone call plan already exists for this reservation")
        if reservation.kind != "general":
            raise ValueError("phone reservation plans are only available for general reservations")
        if reservation.business_type != entity.business_type:
            raise ValueError("business entity type does not match reservation")
        if reservation.entity_id and reservation.entity_id != entity.id:
            raise ValueError("business entity does not match reservation")
        if reservation.business_type == "hotel":
            booking = reservation.booking_request or {}
            if booking.get("hotel_name", "").casefold() != entity.name.casefold():
                raise ValueError("hotel name does not match the selected business")
            if booking.get("phone_number") != entity.phone_number:
                raise ValueError("hotel phone number does not match the selected business")

        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.phone_approval_status == "not_requested",
            )
            .values(
                entity_id=entity.id,
                phone_approval_status="call_plan_ready",
            )
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise ValueError("a phone call plan already exists for this reservation")

        plan = PhoneCallPlanRow(
            id=str(uuid4()),
            reservation_id=reservation.id,
            entity_id=entity.id,
            reservation_inquiry=payload.reservation_inquiry.strip(),
            call_script=payload.call_script.strip(),
            questions=[question.strip() for question in payload.questions],
            price_and_condition_limits=payload.price_and_condition_limits.strip(),
            accept_alternatives=payload.accept_alternatives,
            language=payload.language.value,
        )
        self.session.add(plan)
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type="plan_created",
                actor=admin_actor,
                payload={"phone_approval_status": "call_plan_ready"},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="phone_call_plan_created",
                actor=admin_actor,
                payload={"phone_approval_status": "call_plan_ready"},
            )
        )
        self.session.commit()
        self.session.refresh(reservation)
        self.session.refresh(plan)
        return to_call_plan_record(plan, reservation)

    def get_plan(self, plan_id: UUID) -> tuple[PhoneCallPlanRow, ReservationRow] | None:
        plan = self.session.get(PhoneCallPlanRow, str(plan_id))
        if plan is None:
            return None
        reservation = self.session.get(ReservationRow, plan.reservation_id)
        if reservation is None:
            return None
        return plan, reservation

    def request_approval(
        self,
        plan: PhoneCallPlanRow,
        reservation: ReservationRow,
        admin_actor: str,
        approval_max_age_seconds: int = 86400,
    ) -> CallPlanRecord:
        if reservation.phone_approval_status == CallApprovalStatus.APPROVED.value:
            previous_approval = latest_phone_approval(self.session, plan.id)
            if (
                previous_approval is not None
                and previous_approval.decision == "approved"
                and phone_approval_expired(
                    previous_approval, approval_max_age_seconds
                )
            ):
                claimed_expiry = self.session.execute(
                    update(ReservationRow)
                    .where(
                        ReservationRow.id == reservation.id,
                        ReservationRow.phone_approval_status
                        == CallApprovalStatus.APPROVED.value,
                    )
                    .values(phone_approval_status=CallApprovalStatus.EXPIRED.value)
                )
                if claimed_expiry.rowcount != 1:
                    self.session.rollback()
                    raise ValueError("call approval changed concurrently")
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
                self.session.refresh(reservation)
        if reservation.phone_approval_status not in {
            "call_plan_ready",
            CallApprovalStatus.EXPIRED.value,
        }:
            raise ValueError("call plan is not ready for approval request")
        previous_status = reservation.phone_approval_status
        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.phone_approval_status == previous_status,
            )
            .values(phone_approval_status="awaiting_admin_approval")
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise ValueError("call plan is not ready for approval request")
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type="approval_requested",
                actor=admin_actor,
                payload={"phone_approval_status": "awaiting_admin_approval"},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="phone_approval_requested",
                actor=admin_actor,
                payload={"phone_approval_status": "awaiting_admin_approval"},
            )
        )
        self.session.commit()
        self.session.refresh(reservation)
        self.session.refresh(plan)
        return to_call_plan_record(plan, reservation)

    def decide(
        self,
        plan: PhoneCallPlanRow,
        reservation: ReservationRow,
        decision: str,
        admin_actor: str,
        note: str | None,
    ) -> CallPlanRecord:
        if reservation.phone_approval_status != "awaiting_admin_approval":
            raise ValueError("call plan is not awaiting admin approval")
        if decision == "approved" and not plan.entity.admin_verified:
            raise PermissionError("business phone number must be admin-verified before approval")
        snapshot = {
            "business_name": plan.entity.name,
            "phone_number": plan.entity.phone_number,
            "reservation_inquiry": plan.reservation_inquiry,
            "call_script": plan.call_script,
            "questions": plan.questions,
            "price_and_condition_limits": plan.price_and_condition_limits,
            "accept_alternatives": plan.accept_alternatives,
            "language": plan.language,
            "reservation_request_fingerprint": reservation_request_fingerprint(reservation),
        }
        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.phone_approval_status == "awaiting_admin_approval",
            )
            .values(phone_approval_status=decision)
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise ValueError("call plan is not awaiting admin approval")
        approval_record = {
            "call_plan_id": plan.id,
            "decision": decision,
            "decided_by": admin_actor,
            "decided_at": datetime.now(timezone.utc),
            "phone_snapshot": plan.entity.phone_number,
            "call_plan_snapshot": snapshot,
            "note": note,
        }
        if latest_phone_approval(self.session, plan.id) is None:
            self.session.add(PhoneApprovalRow(**approval_record))
        else:
            self.session.add(PhoneApprovalHistoryRow(**approval_record))
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type=f"approval_{decision}",
                actor=admin_actor,
                note=note,
                payload={"phone_number": plan.entity.phone_number},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="admin_approval_decided",
                actor=admin_actor,
                note=note,
                payload={"decision": decision},
            )
        )
        self.session.commit()
        self.session.refresh(reservation)
        self.session.refresh(plan)
        return to_call_plan_record(plan, reservation)

    def update_status(
        self,
        plan: PhoneCallPlanRow,
        reservation: ReservationRow,
        status: str,
        admin_actor: str,
        note: str | None,
    ) -> CallPlanRecord:
        if self.session.scalar(
            select(PhoneCallRow.id).where(PhoneCallRow.call_plan_id == plan.id)
        ) is not None:
            raise ValueError("Twilio call progress is managed by the phone-call record")
        current = reservation.phone_approval_status
        allowed = {
            "approved": {"calling"},
            "calling": {"call_completed", "call_failed"},
        }
        if status not in allowed.get(current, set()):
            raise ValueError("call status transition requires prior admin approval")
        if current == "approved":
            approval = latest_phone_approval(self.session, plan.id)
            if approval is None:
                raise ValueError("approved decision record is required before call progress")
            current_snapshot = {
                "business_name": plan.entity.name,
                "phone_number": plan.entity.phone_number,
                "reservation_inquiry": plan.reservation_inquiry,
                "call_script": plan.call_script,
                "questions": plan.questions,
                "price_and_condition_limits": plan.price_and_condition_limits,
                "accept_alternatives": plan.accept_alternatives,
            }
            if "language" in approval.call_plan_snapshot:
                current_snapshot["language"] = plan.language
            if "reservation_request_fingerprint" in approval.call_plan_snapshot:
                current_snapshot["reservation_request_fingerprint"] = (
                    reservation_request_fingerprint(reservation)
                )
            if (
                approval.phone_snapshot != plan.entity.phone_number
                or approval.call_plan_snapshot != current_snapshot
            ):
                raise ValueError(
                    "approved phone number, reservation, or call plan has changed"
                )
            if plan.entity.phone_source_type == "auto_search" and not plan.entity.admin_verified:
                raise PermissionError("business phone number must remain admin-verified before calling")
        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.phone_approval_status == current,
            )
            .values(phone_approval_status=status)
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise ValueError("call status changed concurrently; reload and retry")
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type=f"status_{status}",
                actor=admin_actor,
                note=note,
                payload={"from": current, "to": status},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="phone_call_status_changed",
                actor=admin_actor,
                note=note,
                payload={"from": current, "to": status},
            )
        )
        self.session.commit()
        self.session.refresh(reservation)
        self.session.refresh(plan)
        return to_call_plan_record(plan, reservation)

    def revoke_approval(
        self,
        plan: PhoneCallPlanRow,
        reservation: ReservationRow,
        admin_actor: str,
        note: str | None,
    ) -> CallPlanRecord:
        if self.session.scalar(
            select(PhoneCallRow.id).where(PhoneCallRow.call_plan_id == plan.id)
        ) is not None:
            raise ValueError("approval cannot be revoked after a phone-call attempt")
        claimed = self.session.execute(
            update(ReservationRow)
            .where(
                ReservationRow.id == reservation.id,
                ReservationRow.phone_approval_status == "approved",
            )
            .values(phone_approval_status="revoked")
        )
        if claimed.rowcount != 1:
            self.session.rollback()
            raise ValueError("only an unused approved call plan can be revoked")
        self.session.add(
            PhoneCallPlanEventRow(
                call_plan_id=plan.id,
                event_type="approval_revoked",
                actor=admin_actor,
                note=note,
                payload={"from": "approved", "to": "revoked"},
            )
        )
        self.session.add(
            ReservationEventRow(
                reservation_id=reservation.id,
                event_type="admin_approval_revoked",
                actor=admin_actor,
                note=note,
                payload={"from": "approved", "to": "revoked"},
            )
        )
        self.session.commit()
        self.session.refresh(reservation)
        self.session.refresh(plan)
        return to_call_plan_record(plan, reservation)

