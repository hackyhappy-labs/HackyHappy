from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
import hmac
import json
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .assistant.analyzer import (
    AssistantAnalyzeRequest,
    AssistantCreateRequest,
    AssistantProviderSearchRequest,
    analyze_request,
)
from .db import make_engine
from .domain.models import (
    ApprovalDecisionRequest,
    ApprovalRevocationRequest,
    AdapterProcessResultRequest,
    BusinessEntityRecord,
    BusinessEntityCreate,
    BusinessPhoneVerification,
    CallApprovalStatus,
    CallPlanCreate,
    CallPlanRecord,
    CallPlanStatusUpdate,
    ConfirmationEvidence,
    ProviderOperationApprovalRequest,
    ProviderOperationRecord,
    ProviderOperationResultRequest,
    ProviderOperationStartRequest,
    ProviderOperationStatus,
    PhoneApprovalRecord,
    PhoneCallOwnerRecord,
    ProviderSelection,
    ReservationCreate,
    ReservationCancelRequest,
    ReservationRecord,
    ReservationStatus,
    ReservationType,
    ReservationUpdate,
    RailReservationDetails,
    RailSeatPreference,
    StateTransition,
    PhoneCallCreateRequest,
    PhoneCallRecord,
)
from .domain.transitions import can_transition
from .persistence.repository import (
    BusinessRepository,
    PhoneCallRepository,
    ReservationRepository,
    latest_phone_approval,
    phone_approval_expired,
    to_call_plan_record,
    to_record,
)
from .persistence.models import (
    PhoneCallPlanRow,
    ReservationEventRow,
    ReservationRow,
)
from .persistence.provider_repository import (
    ProviderOperationConflict,
    ProviderOperationPreconditionFailed,
)
from .persistence.twilio_repository import (
    PhoneCallConflict,
    PhoneCallPreconditionFailed,
    TwilioCallRepository,
    to_phone_call_owner_record,
    to_phone_call_record,
)
from .providers.adapters import (
    AdapterResult,
    IntegrationState,
    build_adapter_registry,
    get_adapter,
)
from .providers.directories import DirectoryProviderError
from .providers.rail import RailProvider, TimetableProviderError, TimetableQuery
from .security.auth import Principal, require_admin, require_assistant_user, require_user
from .security.evidence import verify_and_store_evidence
from .services.twilio.call_service import TwilioCallService
from .services.twilio.client import TwilioUnavailable, build_twilio_client
from .services.twilio.security import (
    SignatureVerifierUnavailable,
    callback_event_key,
    parse_twilio_form,
    verify_twilio_signature,
)
from .services.providers.operation_service import ProviderOperationService
from .services.telegram.outbox import NotificationOutbox
from .services.telegram.reservations import TelegramReservationService


_RAIL_MANUAL_CHANNELS = {
    ReservationType.RAIL_KORAIL: {
        "label": "Korail 공식 사이트",
        "url": "https://www.korail.com",
    },
    ReservationType.RAIL_SRT: {
        "label": "SRT 공식 사이트",
        "url": "https://etk.srail.kr",
    },
}


def _safe_provider_url(value: object) -> str | None:
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if not parsed.hostname or parsed.username or parsed.password:
        return None
    return value[:1000]


def _selected_schedule_fields(record: dict) -> dict[str, str | int | float | bool]:
    fields: dict[str, str | int | float | bool] = {}
    for key, value in record.items():
        if not isinstance(key, str) or not key or not isinstance(value, (str, int, float, bool)):
            continue
        fields[key[:80]] = value[:240] if isinstance(value, str) else value
        if len(fields) == 20:
            break
    return fields


def _merge_provider_selection(
    payload: AssistantCreateRequest,
) -> tuple[dict, dict | None]:
    selection = payload.provider_selection
    details = dict(payload.reservation_details)
    if selection is None:
        return details, None
    if selection.reservation_type != payload.reservation_type:
        raise HTTPException(status_code=422, detail="Selected provider type does not match the request")

    source_by_type = {
        ReservationType.HOTEL: "naver_local_search",
        ReservationType.RESTAURANT: "naver_local_search",
        ReservationType.HOSPITAL: "hira_hospital_directory",
        ReservationType.RAIL_KORAIL: "korail_openapi_run_plan",
    }
    if source_by_type.get(payload.reservation_type) != selection.source:
        raise HTTPException(status_code=422, detail="Selected result source is not available for this type")

    name_field = {
        ReservationType.HOTEL: "hotel_name",
        ReservationType.RESTAURANT: "restaurant_name",
        ReservationType.HOSPITAL: "hospital_name",
    }.get(payload.reservation_type)
    if name_field:
        selected_name = selection.name.strip()
        existing_name = details.get(name_field)
        if existing_name and str(existing_name).strip().casefold() != selected_name.casefold():
            raise HTTPException(status_code=422, detail="Selected provider does not match reservation details")
        details.setdefault(name_field, selected_name)

    if payload.reservation_type == ReservationType.RAIL_KORAIL:
        search_context = selection.selected_data.get("search_context")
        if not isinstance(search_context, dict) or not isinstance(
            selection.selected_data.get("record"), dict
        ):
            raise HTTPException(status_code=422, detail="Selected rail result is incomplete")
        for field in ("origin", "destination", "travel_date"):
            selected_value = search_context.get(field)
            if selected_value is None:
                raise HTTPException(status_code=422, detail="Selected rail result is incomplete")
            current_value = details.get(field)
            if current_value is not None:
                left = str(current_value).strip()
                right = str(selected_value).strip()
                if field != "travel_date":
                    left, right = left.casefold(), right.casefold()
                if left != right:
                    raise HTTPException(status_code=422, detail="Selected rail result does not match the request")
            details.setdefault(field, selected_value)

    selection_details = selection.model_dump(mode="json")
    selection_details["booking_started"] = False
    selection_details["availability_confirmed"] = False
    if payload.reservation_type in _RAIL_MANUAL_CHANNELS:
        selection_details["manual_channel"] = _RAIL_MANUAL_CHANNELS[payload.reservation_type]
    return details, selection_details


def create_app(settings: Settings | None = None, database_url: str | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    db_engine = make_engine(database_url or active_settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Schema lifecycle is controlled by Alembic, not app startup.
        yield
        db_engine.dispose()

    application = FastAPI(
        title="HackyHappy Reservation Add-on",
        version="0.1.0",
        description="Independent reservation records and timetable lookup boundary.",
        lifespan=lifespan,
    )
    application.state.engine = db_engine
    application.state.adapters = build_adapter_registry(
        naver_client_id=active_settings.naver_client_id,
        naver_client_secret=active_settings.naver_client_secret,
        hira_service_key=active_settings.hira_service_key,
        korail_timetable_url=active_settings.rail_timetable_url,
        korail_service_key=active_settings.rail_service_key,
    )

    @application.exception_handler(OperationalError)
    async def concurrent_database_update(_, __):
        return JSONResponse(
            status_code=409,
            content={"detail": "Concurrent database update; reload and retry"},
        )

    @application.exception_handler(IntegrityError)
    async def database_constraint_conflict(_, __):
        return JSONResponse(
            status_code=409,
            content={"detail": "Request conflicts with an existing record"},
        )

    async def provide_settings() -> Settings:
        return active_settings

    application.dependency_overrides[get_settings] = provide_settings

    async def session_dependency():
        from sqlalchemy.orm import sessionmaker

        factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
        session = factory()
        try:
            yield session
        finally:
            session.close()

    SessionDep = Annotated[Session, Depends(session_dependency)]

    def assistant_public_record(record: ReservationRecord) -> dict:
        data = record.model_dump(mode="json")
        data.pop("owner_id", None)
        data.pop("approval_status", None)
        data.pop("phone_approval_status", None)
        data["confirmation_evidence"] = None
        data["cancellation_evidence"] = None
        return data

    def enqueue_reservation_status_notification(
        session: Session, reservation_id: UUID
    ) -> None:
        if not active_settings.telegram_enabled:
            return
        reservation = ReservationRepository(session).get(reservation_id)
        if reservation is None:
            return
        labels = {
            ReservationStatus.AWAITING_ADMIN.value: "관리자 승인 대기",
            ReservationStatus.SUBMITTED.value: "업체 처리 요청 전송",
            ReservationStatus.PENDING_CONFIRMATION.value: "업체 결과 확인 대기",
            ReservationStatus.CONFIRMED.value: "증거 검증을 거쳐 예약 확정",
            ReservationStatus.FAILED.value: "예약 처리 실패",
            ReservationStatus.UNKNOWN.value: "결과 미확인",
            ReservationStatus.CANCEL_REQUESTED.value: "취소 검토 대기",
            ReservationStatus.CANCELLED.value: "취소 완료",
        }
        label = labels.get(reservation.status, reservation.status)
        event_key = f"reservation:{reservation.id}:status:{reservation.status}"
        outbox = NotificationOutbox(session)
        outbox.enqueue(
            f"{event_key}:admin",
            active_settings.telegram_admin_chat_ids,
            f"예약 상태가 변경되었습니다. ID: {reservation.id}; 상태: {label}.",
        )
        user_chat_id = next(
            (
                telegram_user_id
                for telegram_user_id, subject in active_settings.telegram_user_subjects.items()
                if subject == reservation.owner_id
            ),
            None,
        )
        if user_chat_id is not None:
            outbox.enqueue(
                f"{event_key}:user",
                [user_chat_id],
                f"예약 상태가 변경되었습니다: {label}. 예약 ID: {reservation.id}",
            )
        session.commit()

    def enqueue_provider_operation_notification(
        session: Session, operation: ProviderOperationRecord
    ) -> None:
        if not active_settings.telegram_enabled:
            return
        reservation = ReservationRepository(session).get(operation.reservation_id)
        if reservation is None:
            return
        event_key = f"provider-operation:{operation.id}:status:{operation.status.value}"
        outbox = NotificationOutbox(session)
        outbox.enqueue(
            f"{event_key}:admin",
            active_settings.telegram_admin_chat_ids,
            f"예약 Provider 작업 업데이트. 예약 ID: {reservation.id}; "
            f"작업: {operation.operation.value}; 상태: {operation.status.value}.",
        )
        user_chat_id = next(
            (
                telegram_user_id
                for telegram_user_id, subject in active_settings.telegram_user_subjects.items()
                if subject == reservation.owner_id
            ),
            None,
        )
        if user_chat_id is not None:
            outbox.enqueue(
                f"{event_key}:user",
                [user_chat_id],
                f"예약 처리 상태: {operation.status.value}. "
                f"예약 상태: {reservation.status}.",
            )
        session.commit()

    def enqueue_phone_approval_notification(
        session: Session, reservation_id: str, decision: str
    ) -> None:
        if not active_settings.telegram_enabled:
            return
        reservation = ReservationRepository(session).get(UUID(reservation_id))
        if reservation is None:
            return
        plan = session.scalar(
            select(PhoneCallPlanRow).where(
                PhoneCallPlanRow.reservation_id == reservation_id
            )
        )
        approval = latest_phone_approval(session, plan.id) if plan is not None else None
        approval_id = str(approval.id) if approval is not None else "unknown"
        event_key = f"phone-approval:{reservation_id}:{approval_id}:{decision}"
        if decision == CallApprovalStatus.APPROVED.value:
            user_text = "전화 요청이 관리자 승인되었습니다. 업체 전화가 아직 진행되지 않았으며 예약도 확정되지 않았습니다."
            admin_text = f"예약 {reservation_id}의 전화 요청이 승인되었습니다."
        elif decision == CallApprovalStatus.REVOKED.value:
            user_text = "전화 요청 승인이 철회되었습니다. 이 승인은 업체 전화나 예약 확정을 의미하지 않습니다."
            admin_text = f"예약 {reservation_id}의 전화 요청 승인이 철회되었습니다."
        else:
            user_text = "전화 요청이 관리자에 의해 거절되었습니다. 예약은 접수 상태로 유지됩니다."
            admin_text = f"예약 {reservation_id}의 전화 요청이 거절되었습니다."
        outbox = NotificationOutbox(session)
        outbox.enqueue(
            f"{event_key}:admin",
            active_settings.telegram_admin_chat_ids,
            admin_text,
        )
        user_chat_id = next(
            (
                telegram_user_id
                for telegram_user_id, subject in active_settings.telegram_user_subjects.items()
                if subject == reservation.owner_id
            ),
            None,
        )
        if user_chat_id is not None:
            outbox.enqueue(f"{event_key}:user", [user_chat_id], user_text)
        session.commit()

    def effective_phone_approval_status(session: Session, reservation: ReservationRow) -> str:
        status = reservation.phone_approval_status
        if status != CallApprovalStatus.APPROVED.value:
            return status
        plan = session.scalar(
            select(PhoneCallPlanRow).where(
                PhoneCallPlanRow.reservation_id == reservation.id
            )
        )
        approval = latest_phone_approval(session, plan.id) if plan else None
        if (
            approval is not None
            and approval.decision == CallApprovalStatus.APPROVED.value
            and phone_approval_expired(
                approval, active_settings.twilio_approval_max_age_seconds
            )
        ):
            return CallApprovalStatus.EXPIRED.value
        return status

    @application.get("/health", tags=["system"])
    async def health(session: SessionDep):
        try:
            session.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
        return {"status": "ok", "database": "ok"}

    @application.post("/api/v1/reservations", response_model=ReservationRecord, status_code=201)
    async def create_reservation(
        payload: ReservationCreate,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        if payload.entity_id:
            entity = BusinessRepository(session).get(payload.entity_id)
            if entity is None:
                raise HTTPException(status_code=404, detail="Business entity not found")
            if entity.business_type != payload.business_type.value:
                raise HTTPException(status_code=422, detail="Business type does not match entity")
            if payload.hotel_request and payload.hotel_request.phone_number != entity.phone_number:
                raise HTTPException(status_code=422, detail="Hotel phone number does not match entity")
        try:
            record = ReservationRepository(session).create(
                payload, actor=principal.subject, owner_id=principal.subject
            )
            if principal.role != "admin":
                record.owner_id = None
            return record
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/api/v1/assistant/reservations", tags=["assistant"])
    async def assistant_list_reservations(
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
        reservation_type: ReservationType | None = None,
        status: ReservationStatus | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        records = ReservationRepository(session).list(
            reservation_type, status, limit, offset, owner_id=principal.subject
        )
        return [assistant_public_record(record) for record in records]

    @application.get("/api/v1/assistant/reservations/{reservation_id}", tags=["assistant"])
    async def assistant_get_reservation(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        row = ReservationRepository(session).get(reservation_id, owner_id=principal.subject)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        return assistant_public_record(to_record(row))

    @application.get(
        "/api/v1/assistant/reservations/{reservation_id}/status", tags=["assistant"]
    )
    async def assistant_reservation_status(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        row = ReservationRepository(session).get(reservation_id, owner_id=principal.subject)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        approval = effective_phone_approval_status(session, row)
        if approval not in {"approved", "rejected", "revoked", "expired", "not_requested"}:
            approval = "pending"
        return {
            "reservation_id": row.id,
            "reservation_type": row.reservation_type,
            "reservation_status": row.status,
            "approval_status": approval,
            "updated_at": row.updated_at,
        }

    @application.get(
        "/api/v1/assistant/reservations/{reservation_id}/events", tags=["assistant"]
    )
    async def assistant_reservation_events(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        row = ReservationRepository(session).get(reservation_id, owner_id=principal.subject)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        safe_events = {
            "created", "status_changed", "reservation_updated", "admin_approval_decided",
            "admin_approval_revoked", "confirmation_evidence_added", "cancellation_evidence_added",
        }
        events = session.scalars(
            select(ReservationEventRow)
            .where(ReservationEventRow.reservation_id == row.id)
            .order_by(ReservationEventRow.id)
        ).all()
        response = []
        for event in events:
            if event.event_type not in safe_events:
                continue
            payload = event.payload or {}
            if event.event_type in {"confirmation_evidence_added", "cancellation_evidence_added", "status_changed"}:
                payload = {key: payload[key] for key in ("from", "to") if key in payload}
            elif event.event_type == "admin_approval_decided":
                payload = {"decision": payload.get("decision")}
            elif event.event_type == "admin_approval_revoked":
                payload = {"from": "approved", "to": "revoked"}
            response.append({
                "event_id": event.id,
                "event_type": event.event_type,
                "actor": "you" if event.actor == principal.subject else "admin",
                "note": None,
                "payload": payload,
                "created_at": event.created_at,
            })
        return response

    @application.post(
        "/api/v1/assistant/reservations/{reservation_id}/cancel-request", tags=["assistant"]
    )
    async def assistant_cancel_request(
        reservation_id: UUID,
        payload: ReservationCancelRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        repository = ReservationRepository(session)
        row = repository.get(reservation_id, owner_id=principal.subject)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        if not can_transition(ReservationStatus(row.status), ReservationStatus.CANCEL_REQUESTED):
            raise HTTPException(status_code=409, detail="Reservation cannot be cancelled in its current state")
        try:
            record = repository.transition(
                row, ReservationStatus.CANCEL_REQUESTED, principal.subject, payload.note
            )
            enqueue_reservation_status_notification(session, reservation_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return assistant_public_record(record)

    @application.post("/api/v1/assistant/providers/search", tags=["assistant"])
    async def assistant_search_providers(
        payload: AssistantProviderSearchRequest,
        _: Annotated[Principal, Depends(require_assistant_user)],
    ):
        adapter = application.state.adapters.get(payload.reservation_type)
        if adapter is None:
            raise HTTPException(status_code=409, detail="No provider search is available")
        if payload.reservation_type in {
            ReservationType.RAIL_KORAIL,
            ReservationType.RAIL_SRT,
        }:
            search_details = payload.rail_request.model_dump(mode="json")
        else:
            query = payload.query
            if payload.region:
                query = f"{query} {payload.region}"
            search_details = {"search_query": query}

        try:
            result = await adapter.search(search_details)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Provider search request is invalid") from exc
        except (DirectoryProviderError, TimetableProviderError) as exc:
            raise HTTPException(status_code=502, detail="Configured provider search failed") from exc

        candidates = []
        is_live_search = (
            result.integration_state == IntegrationState.LIVE
            and result.live_data
            and result.supported
        )
        if is_live_search:
            source = result.data.get("source")
            if source == "korail_openapi_run_plan":
                records = result.data.get("trains", [])
                if isinstance(records, list):
                    for index, record in enumerate(records, start=1):
                        if not isinstance(record, dict):
                            continue
                        public_record = _selected_schedule_fields(record)
                        train_number = next(
                            (
                                str(value)
                                for key, value in public_record.items()
                                if key.casefold().replace("_", "")
                                in {"trainno", "trnno", "trainnumber"}
                                and str(value).strip()
                            ),
                            None,
                        )
                        name = (
                            f"운행계획 열차 {train_number}"
                            if train_number
                            else f"Korail 운행계획 결과 {index}"
                        )
                        candidate = ProviderSelection(
                            reservation_type=payload.reservation_type,
                            source=source,
                            name=name,
                            selected_data={
                                "record": public_record,
                                "search_context": payload.rail_request.model_dump(mode="json"),
                            },
                        )
                        candidates.append(candidate.model_dump(mode="json"))
            elif source in {"naver_local_search", "hira_hospital_directory"}:
                records = result.data.get("results", [])
                if isinstance(records, list):
                    for record in records:
                        if not isinstance(record, dict):
                            continue
                        name = record.get("name")
                        if not isinstance(name, str) or not name.strip():
                            continue
                        candidate = ProviderSelection(
                            reservation_type=payload.reservation_type,
                            source=source,
                            name=name[:160],
                            address=(
                                str(record.get("road_address") or record.get("address") or "")[:240]
                                or None
                            ),
                            telephone=(
                                str(record.get("telephone") or "")[:32] or None
                            ),
                            directory_url=_safe_provider_url(record.get("source_url")),
                            homepage_url=_safe_provider_url(record.get("homepage")),
                            selected_data={
                                key: str(record.get(key) or "")[:500]
                                for key in ("category", "description", "road_address")
                                if record.get(key)
                            },
                        )
                        candidates.append(candidate.model_dump(mode="json"))

        manual_channel = _RAIL_MANUAL_CHANNELS.get(payload.reservation_type)
        limitations = [
            "검색 후보는 가용성이나 예약 성공을 의미하지 않습니다.",
            "선택 정보는 미검증 상태이며 관리자 검토가 필요합니다.",
            "이 검색은 예약·전화·결제·발권을 실행하지 않습니다.",
        ]
        if payload.reservation_type == ReservationType.RAIL_KORAIL:
            limitations.append(
                "Korail 운행계획 결과는 KTX 전용 또는 좌석 재고로 한정되지 않습니다."
            )
        return {
            "reservation_type": payload.reservation_type,
            "integration_state": result.integration_state,
            "source": result.data.get("source"),
            "live_search": is_live_search,
            "external_request_sent": result.external_request_sent,
            "results": candidates,
            "selection_available": bool(candidates),
            "manual_channel": (
                {
                    **manual_channel,
                    "booking_started": False,
                }
                if manual_channel
                else {
                    "label": "업체에 직접 확인",
                    "url": None,
                    "booking_started": False,
                }
            ),
            "limitations": limitations,
        }

    @application.post("/api/v1/assistant/reservations/analyze", tags=["assistant"])
    async def analyze_assistant_reservation(
        payload: AssistantAnalyzeRequest,
        _: Annotated[Principal, Depends(require_assistant_user)],
    ):
        return analyze_request(
            payload.text, payload.reservation_type, payload.collected_information
        )

    @application.post(
        "/api/v1/webhooks/telegram",
        status_code=204,
        tags=["telegram"],
        include_in_schema=False,
    )
    async def telegram_webhook(
        request: Request,
        session: SessionDep,
        secret_token: Annotated[
            str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")
        ] = None,
    ):
        if (
            not active_settings.telegram_enabled
            or not active_settings.telegram_bot_token
            or not active_settings.telegram_webhook_secret
        ):
            raise HTTPException(status_code=503, detail="Telegram integration is not configured")
        if not secret_token or not hmac.compare_digest(
            secret_token, active_settings.telegram_webhook_secret
        ):
            raise HTTPException(status_code=403, detail="Invalid webhook authentication")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 65536:
                raise HTTPException(status_code=413, detail="Webhook payload is too large")
        try:
            update = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid webhook payload") from exc
        if not isinstance(update, dict):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")
        TelegramReservationService(session, active_settings).handle_update(update)
        return Response(status_code=204)

    @application.post(
        "/api/v1/assistant/reservations",
        response_model=ReservationRecord,
        status_code=201,
        tags=["assistant"],
    )
    async def create_assistant_reservation(
        payload: AssistantCreateRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        if not payload.confirmed:
            raise HTTPException(
                status_code=409,
                detail="Explicit user confirmation is required before reservation creation",
            )
        if payload.reservation_type == ReservationType.OTHER:
            raise HTTPException(status_code=422, detail="Unsupported reservation type")
        reservation_details, selection_details = _merge_provider_selection(payload)
        analysis = analyze_request(
            payload.text,
            payload.reservation_type,
            reservation_details,
        )
        if not analysis["ready_for_confirmation"]:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Reservation details are incomplete or invalid",
                    "missing_fields": analysis["missing_fields"],
                },
            )
        from .domain.models import ReservationCreate, ReservationStatus

        selected_business_name = (
            payload.provider_selection.name
            if payload.provider_selection
            and payload.reservation_type
            in {ReservationType.HOTEL, ReservationType.RESTAURANT, ReservationType.HOSPITAL}
            else None
        )
        service_name = (
            selected_business_name or payload.service_name or analysis.get("service_name") or ""
        ).strip()
        if not service_name:
            raise HTTPException(status_code=422, detail="Service name is required")
        provider_name = (
            "srt" if payload.reservation_type == ReservationType.RAIL_SRT
            else "korail" if payload.reservation_type == ReservationType.RAIL_KORAIL
            else service_name
        )
        intake_form = dict(analysis["intake_form"])
        intake_form["user_confirmed"] = True
        if payload.reservation_type in _RAIL_MANUAL_CHANNELS:
            intake_form["manual_channel"] = {
                **_RAIL_MANUAL_CHANNELS[payload.reservation_type],
                "booking_started": False,
            }
        intake_details: dict[str, object] = {"intake_form": intake_form}
        if selection_details is not None:
            intake_details["provider_selection"] = selection_details
        if payload.provider_selection is not None:
            selection = payload.provider_selection
            intake_form["search_result_source"] = selection.source
            intake_form["provider_contact_candidate"] = selection.telephone
            intake_form["provider_contact_candidate_status"] = (
                "unverified" if selection.telephone else "not_provided"
            )
            intake_form["provider_links"] = {
                key: value
                for key, value in {
                    "directory": _safe_provider_url(
                        str(selection.directory_url) if selection.directory_url else None
                    ),
                    "homepage": _safe_provider_url(
                        str(selection.homepage_url) if selection.homepage_url else None
                    ),
                }.items()
                if value
            }
            if selection_details and selection_details.get("manual_channel"):
                intake_form["manual_channel"] = selection_details["manual_channel"]
        try:
            request = ReservationCreate(
                reservation_type=payload.reservation_type,
                provider=provider_name,
                user_request=payload.text.strip(),
                reservation_details=analysis["reservation_details"],
                details=intake_details,
                idempotency_key=payload.idempotency_key,
            )
            normalized = get_adapter(payload.reservation_type).validate(
                request.reservation_details or {}
            )
            if normalized != request.reservation_details:
                request = request.model_copy(update={"reservation_details": normalized})
            repository = ReservationRepository(session)
            record = repository.create(
                request, actor=principal.subject, owner_id=principal.subject
            )
            if record.status == ReservationStatus.DRAFT:
                row = repository.get(record.id)
                if row is not None:
                    record = repository.transition(
                        row,
                        ReservationStatus.AWAITING_ADMIN,
                        principal.subject,
                        "AI assistant request submitted after explicit user confirmation",
                    )
            enqueue_reservation_status_notification(session, record.id)
            return assistant_public_record(record)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422, detail="Reservation details failed server validation"
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/api/v1/reservations/{reservation_id}")
    async def get_reservation(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        row = ReservationRepository(session).get(
            reservation_id,
            owner_id=None if principal.role == "admin" else principal.subject,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        record = to_record(row).model_dump(mode="json")
        if principal.role != "admin":
            record.pop("owner_id", None)
            record.pop("approval_status", None)
            record.pop("phone_approval_status", None)
            # Keep the legacy response key while withholding any evidence metadata.
            record["confirmation_evidence"] = None
            record["cancellation_evidence"] = None
        return record

    @application.patch("/api/v1/reservations/{reservation_id}", tags=["reservations"])
    async def update_reservation(
        reservation_id: UUID,
        payload: ReservationUpdate,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        repository = ReservationRepository(session)
        owner_id = None if principal.role == "admin" else principal.subject
        row = repository.get(reservation_id, owner_id=owner_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        try:
            record = repository.update(row, payload, principal.subject, owner_id=owner_id)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail="Reservation details are invalid") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        data = record.model_dump(mode="json")
        if principal.role != "admin":
            data.pop("owner_id", None)
            data.pop("approval_status", None)
            data.pop("phone_approval_status", None)
            data["confirmation_evidence"] = None
            data["cancellation_evidence"] = None
        return data

    @application.post(
        "/api/v1/reservations/{reservation_id}/cancel-request",
        tags=["reservations"],
    )
    async def request_reservation_cancellation(
        reservation_id: UUID,
        payload: ReservationCancelRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        owner_id = None if principal.role == "admin" else principal.subject
        repository = ReservationRepository(session)
        row = repository.get(reservation_id, owner_id=owner_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        if not can_transition(ReservationStatus(row.status), ReservationStatus.CANCEL_REQUESTED):
            raise HTTPException(status_code=409, detail="Reservation cannot be cancelled in its current state")
        try:
            record = repository.transition(
                row,
                ReservationStatus.CANCEL_REQUESTED,
                principal.subject,
                payload.note,
            )
            enqueue_reservation_status_notification(session, reservation_id)
            data = record.model_dump(mode="json")
            if principal.role != "admin":
                data.pop("owner_id", None)
                data.pop("approval_status", None)
                data.pop("phone_approval_status", None)
                data["confirmation_evidence"] = None
                data["cancellation_evidence"] = None
            return data
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/api/v1/reservations/{reservation_id}/events", tags=["reservations"])
    async def get_reservation_events(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        owner_id = None if principal.role == "admin" else principal.subject
        reservation = ReservationRepository(session).get(reservation_id, owner_id=owner_id)
        if reservation is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        events = session.scalars(
            select(ReservationEventRow)
            .where(ReservationEventRow.reservation_id == reservation.id)
            .order_by(ReservationEventRow.id)
        ).all()
        is_admin = principal.role == "admin"
        response_events = []
        for event in events:
            if not is_admin and event.event_type not in {
                "created",
                "status_changed",
                "reservation_updated",
                "admin_approval_decided",
                "admin_approval_revoked",
                "confirmation_evidence_added",
                "cancellation_evidence_added",
            }:
                continue
            payload = event.payload
            if not is_admin and event.event_type in {
                "confirmation_evidence_added",
                "cancellation_evidence_added",
            }:
                payload = {key: payload[key] for key in ("from", "to") if key in payload}
            elif not is_admin and event.event_type == "admin_approval_decided":
                payload = {"decision": payload.get("decision")}
            elif not is_admin and event.event_type == "admin_approval_revoked":
                payload = {"from": "approved", "to": "revoked"}
            elif not is_admin and event.event_type == "status_changed":
                payload = {key: payload[key] for key in ("from", "to") if key in payload}
            response_events.append({
                "event_id": event.id,
                "event_type": event.event_type,
                "actor": (
                    "you"
                    if not is_admin and event.actor == principal.subject
                    else "admin" if not is_admin else event.actor
                ),
                "note": event.note if is_admin else None,
                "payload": payload,
                "created_at": event.created_at,
            })
        return response_events

    @application.get("/api/v1/reservations", tags=["reservations"])
    async def list_reservations(
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
        reservation_type: ReservationType | None = None,
        status: ReservationStatus | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        owner_id = None if principal.role == "admin" else principal.subject
        records = ReservationRepository(session).list(
            reservation_type, status, limit, offset, owner_id=owner_id
        )
        if principal.role == "admin":
            return records
        public_records = []
        for record in records:
            data = record.model_dump(mode="json")
            data.pop("owner_id", None)
            data.pop("approval_status", None)
            data.pop("phone_approval_status", None)
            data["confirmation_evidence"] = None
            data["cancellation_evidence"] = None
            public_records.append(data)
        return public_records

    @application.get("/api/v1/reservations/{reservation_id}/status", tags=["reservations"])
    async def get_reservation_status(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        row = ReservationRepository(session).get(
            reservation_id,
            owner_id=None if principal.role == "admin" else principal.subject,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        response = {
            "reservation_id": row.id,
            "reservation_type": row.reservation_type,
            "reservation_status": row.status,
            "updated_at": row.updated_at,
        }
        if principal.role == "admin":
            response["approval_status"] = row.phone_approval_status
        return response

    @application.get("/api/v1/reservations/{reservation_id}/approval-status", tags=["reservations"])
    async def get_reservation_approval_status(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_user)],
    ):
        row = ReservationRepository(session).get(
            reservation_id,
            owner_id=None if principal.role == "admin" else principal.subject,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        plan = session.scalar(
            select(PhoneCallPlanRow).where(PhoneCallPlanRow.reservation_id == row.id)
        )
        approval = (
            latest_phone_approval(session, plan.id)
            if plan
            else None
        )
        effective_status = effective_phone_approval_status(session, row)
        if principal.role == "admin":
            response = {
                "reservation_id": row.id,
                "approval_status": effective_status,
            }
        else:
            public_status = effective_status
            if public_status not in {"approved", "rejected", "revoked", "expired"}:
                public_status = "not_requested" if public_status == "not_requested" else "pending"
            response = {
                "reservation_id": row.id,
                "approval_status": public_status,
            }
        if approval is None:
            response["approval_record"] = None
        elif principal.role == "admin":
            response["approval_record"] = {
                "decision": approval.decision,
                "decided_by": approval.decided_by,
                "decided_at": approval.decided_at,
                "expires_at": (
                    approval.decided_at
                    + timedelta(seconds=active_settings.twilio_approval_max_age_seconds)
                    if approval.decision == "approved"
                    else None
                ),
                "phone_snapshot": approval.phone_snapshot,
                "call_plan_snapshot": approval.call_plan_snapshot,
                "note": approval.note,
            }
        else:
            response["approval_record"] = {
                "decision": approval.decision,
                "decided_at": approval.decided_at,
                "expires_at": (
                    approval.decided_at
                    + timedelta(seconds=active_settings.twilio_approval_max_age_seconds)
                    if approval.decision == "approved"
                    else None
                ),
            }
        return response

    @application.get("/api/v1/reservations/{reservation_id}/evidence", tags=["reservations"])
    async def get_reservation_evidence(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        row = ReservationRepository(session).get(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        if row.confirmation_evidence is None and row.cancellation_evidence is None:
            raise HTTPException(status_code=404, detail="Confirmation evidence not found")
        return {
            "reservation_id": row.id,
            "confirmation_evidence": row.confirmation_evidence,
            "cancellation_evidence": row.cancellation_evidence,
        }

    @application.get("/api/v1/reservation-types/{reservation_type}/capabilities", tags=["adapters"])
    async def adapter_capabilities(
        reservation_type: ReservationType,
        _: Annotated[Principal, Depends(require_user)],
    ):
        adapter = application.state.adapters.get(reservation_type)
        if adapter is None:
            return {
                "reservation_type": reservation_type,
                "integration_state": IntegrationState.NOT_CONNECTED,
                "operations": [],
                "live_booking": False,
            }
        integration_state = getattr(
            adapter, "integration_state", IntegrationState.NOT_CONNECTED
        )
        live = integration_state == IntegrationState.LIVE
        return {
            "reservation_type": reservation_type,
            "integration_state": integration_state,
            "capabilities": adapter.capabilities.__dict__,
            "operations": [
                name for name, supported in adapter.capabilities.__dict__.items() if supported
            ],
            "live_search": live and adapter.capabilities.search,
            "live_availability": live and adapter.capabilities.check_availability,
            "live_booking": live and adapter.capabilities.submit,
            "external_request_sent": False,
        }

    async def run_adapter_operation(reservation_id: UUID, session: Session):
        row = ReservationRepository(session).get(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        try:
            reservation_type = ReservationType(row.reservation_type)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail="No adapter is available for this reservation type") from exc
        adapter = application.state.adapters.get(reservation_type)
        if adapter is None:
            raise HTTPException(status_code=409, detail="No adapter is available for this reservation type")
        return row, adapter

    def adapter_request_details(row: ReservationRow) -> dict:
        return (
            row.reservation_details
            or row.booking_request
            or row.rail_request
            or row.details
        )

    @application.post(
        "/api/v1/reservations/{reservation_id}/search",
        response_model=AdapterResult,
        tags=["adapters"],
    )
    async def search_reservation(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        row, adapter = await run_adapter_operation(reservation_id, session)
        try:
            return await adapter.search(adapter_request_details(row))
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Reservation search details are invalid") from exc
        except (DirectoryProviderError, TimetableProviderError) as exc:
            raise HTTPException(status_code=502, detail="Configured provider search failed") from exc

    @application.post(
        "/api/v1/reservations/{reservation_id}/availability",
        response_model=AdapterResult,
        tags=["adapters"],
    )
    async def check_reservation_availability(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        row, adapter = await run_adapter_operation(reservation_id, session)
        try:
            return await adapter.check_availability(adapter_request_details(row))
        except (ValidationError, ValueError) as exc:
            raise HTTPException(
                status_code=422, detail="Reservation availability details are invalid"
            ) from exc

    @application.post(
        "/api/v1/reservations/{reservation_id}/prepare-request",
        response_model=AdapterResult,
        tags=["adapters"],
    )
    async def prepare_reservation_request(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        row, adapter = await run_adapter_operation(reservation_id, session)
        return await adapter.prepare_request(adapter_request_details(row))

    @application.post(
        "/api/v1/reservations/{reservation_id}/process-result",
        response_model=AdapterResult,
        tags=["adapters"],
    )
    async def process_reservation_result(
        reservation_id: UUID,
        payload: AdapterProcessResultRequest,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        _, adapter = await run_adapter_operation(reservation_id, session)
        return await adapter.process_result(payload.result)

    @application.post(
        "/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        tags=["provider-operations"],
    )
    async def decide_provider_approval(
        reservation_id: UUID,
        payload: ProviderOperationApprovalRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        try:
            return ProviderOperationService(session).approve(
                reservation_id, payload, principal.subject
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ProviderOperationConflict, ProviderOperationPreconditionFailed) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/admin/reservations/{reservation_id}/provider-operations",
        response_model=ProviderOperationRecord,
        tags=["provider-operations"],
    )
    async def start_provider_operation(
        reservation_id: UUID,
        payload: ProviderOperationStartRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        try:
            operation = await ProviderOperationService(session).start(
                reservation_id, payload, principal.subject
            )
            enqueue_provider_operation_notification(session, operation)
            return operation
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ProviderOperationConflict, ProviderOperationPreconditionFailed) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get(
        "/api/v1/admin/reservations/{reservation_id}/provider-operations",
        response_model=list[ProviderOperationRecord],
        tags=["provider-operations"],
    )
    async def list_provider_operations(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        row = ReservationRepository(session).get(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        return ProviderOperationService(session).list(reservation_id)

    @application.get(
        "/api/v1/admin/reservations/{reservation_id}/provider-operations/{operation_id}",
        response_model=ProviderOperationRecord,
        tags=["provider-operations"],
    )
    async def get_provider_operation(
        reservation_id: UUID,
        operation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        operation = ProviderOperationService(session).get(
            reservation_id, operation_id
        )
        if operation is None:
            raise HTTPException(status_code=404, detail="Provider operation not found")
        return operation

    @application.post(
        "/api/v1/admin/reservations/{reservation_id}/provider-operations/{operation_id}/result",
        response_model=ProviderOperationRecord,
        tags=["provider-operations"],
    )
    async def record_provider_result(
        reservation_id: UUID,
        operation_id: UUID,
        payload: ProviderOperationResultRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        try:
            operation = ProviderOperationService(session).record_result(
                reservation_id,
                operation_id,
                payload.status,
                payload.provider_reference,
                payload.reservation_number,
                payload.summary,
                principal.subject,
            )
            enqueue_provider_operation_notification(session, operation)
            enqueue_reservation_status_notification(session, reservation_id)
            return operation
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProviderOperationPreconditionFailed as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/admin/reservations/{reservation_id}/provider-operations/{operation_id}/evidence",
        response_model=ProviderOperationRecord,
        tags=["provider-operations"],
    )
    async def add_provider_operation_evidence(
        reservation_id: UUID,
        operation_id: UUID,
        request: Request,
        source: Annotated[str, Query(min_length=1, max_length=120)],
        reference: Annotated[str, Query(min_length=1, max_length=240)],
        sha256: Annotated[str, Query(min_length=64, max_length=64)],
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        service = ProviderOperationService(session)
        operation = service.get(reservation_id, operation_id)
        if operation is None:
            raise HTTPException(status_code=404, detail="Provider operation not found")
        if operation.status != ProviderOperationStatus.PENDING_CONFIRMATION:
            raise HTTPException(
                status_code=409, detail="Provider operation is not awaiting evidence"
            )
        try:
            artifact_key, byte_count = await verify_and_store_evidence(
                request.stream(),
                sha256,
                active_settings.evidence_dir,
                reservation_id,
                active_settings.evidence_max_bytes,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Evidence file is invalid") from exc
        evidence = ConfirmationEvidence(
            source=source,
            reference=reference,
            evidence_hash=sha256.lower(),
            artifact_key=artifact_key,
            verified_at=datetime.now(timezone.utc),
            metadata={"size_bytes": byte_count},
        )
        try:
            operation = service.attach_evidence(
                reservation_id, operation_id, evidence, principal.subject
            )
            enqueue_provider_operation_notification(session, operation)
            enqueue_reservation_status_notification(session, reservation_id)
            return operation
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProviderOperationPreconditionFailed as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/businesses", response_model=BusinessEntityRecord,
        status_code=201, tags=["businesses"]
    )
    async def create_business(
        payload: BusinessEntityCreate,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        # `auto_search` records are accepted as imported/manual data only; no search service runs.
        return BusinessRepository(session).create(payload)

    @application.get("/api/v1/businesses", response_model=list[BusinessEntityRecord], tags=["businesses"])
    async def list_businesses(
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        return BusinessRepository(session).list()

    @application.post("/api/v1/businesses/{entity_id}/verify-phone", tags=["businesses"])
    async def verify_business_phone(
        entity_id: UUID,
        payload: BusinessPhoneVerification,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        repository = BusinessRepository(session)
        entity = repository.get(entity_id)
        if entity is None:
            raise HTTPException(status_code=404, detail="Business entity not found")
        if entity.phone_source_type != "auto_search":
            raise HTTPException(status_code=409, detail="Only auto-search-sourced numbers need verification")
        return repository.set_verified(entity, payload.verified)

    @application.post("/api/v1/call-plans", response_model=CallPlanRecord, tags=["phone-approval"])
    async def create_call_plan(
        payload: CallPlanCreate,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        try:
            return PhoneCallRepository(session).create_plan(payload, principal.subject)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/call-plans/{plan_id}/request-approval",
        response_model=CallPlanRecord,
        tags=["phone-approval"],
    )
    async def request_call_approval(
        plan_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        repository = PhoneCallRepository(session)
        found = repository.get_plan(plan_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Call plan not found")
        try:
            return repository.request_approval(
                *found,
                principal.subject,
                active_settings.twilio_approval_max_age_seconds,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/call-plans/{plan_id}/decision",
        response_model=CallPlanRecord,
        tags=["phone-approval"],
    )
    async def decide_call_approval(
        plan_id: UUID,
        payload: ApprovalDecisionRequest,
        session: SessionDep,
        admin_actor: Annotated[str, Header(alias="X-Admin-Actor", min_length=1, max_length=120)],
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        # The actor label is accepted only after admin-token authentication.
        if not admin_actor.strip():
            raise HTTPException(status_code=422, detail="X-Admin-Actor must not be blank")
        if admin_actor.strip() != principal.subject:
            raise HTTPException(status_code=403, detail="X-Admin-Actor does not match authenticated administrator")
        repository = PhoneCallRepository(session)
        found = repository.get_plan(plan_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Call plan not found")
        try:
            record = repository.decide(
                *found, payload.decision.value, principal.subject, payload.note
            )
            enqueue_phone_approval_notification(
                session, found[1].id, payload.decision.value
            )
            return record
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get(
        "/api/v1/call-plans/{plan_id}", response_model=CallPlanRecord, tags=["phone-approval"]
    )
    async def get_call_plan(
        plan_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        found = PhoneCallRepository(session).get_plan(plan_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Call plan not found")
        return to_call_plan_record(*found)

    @application.post(
        "/api/v1/call-plans/{plan_id}/revoke",
        response_model=CallPlanRecord,
        tags=["phone-approval"],
    )
    async def revoke_call_approval(
        plan_id: UUID,
        payload: ApprovalRevocationRequest,
        session: SessionDep,
        admin_actor: Annotated[str, Header(alias="X-Admin-Actor", min_length=1, max_length=120)],
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        if not admin_actor.strip():
            raise HTTPException(status_code=422, detail="X-Admin-Actor must not be blank")
        if admin_actor.strip() != principal.subject:
            raise HTTPException(status_code=403, detail="X-Admin-Actor does not match authenticated administrator")
        found = PhoneCallRepository(session).get_plan(plan_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Call plan not found")
        try:
            record = PhoneCallRepository(session).revoke_approval(
                *found, principal.subject, payload.note
            )
            enqueue_phone_approval_notification(
                session, found[1].id, CallApprovalStatus.REVOKED.value
            )
            return record
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get(
        "/api/v1/call-plans/{plan_id}/approval",
        response_model=PhoneApprovalRecord,
        tags=["phone-approval"],
    )
    async def get_call_approval(
        plan_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        approval = latest_phone_approval(session, str(plan_id))
        if approval is None:
            raise HTTPException(status_code=404, detail="Approval record not found")
        expires_at = approval.decided_at + timedelta(
            seconds=active_settings.twilio_approval_max_age_seconds
        ) if approval.decision == "approved" else None
        return PhoneApprovalRecord(
            call_plan_id=UUID(approval.call_plan_id),
            decision=approval.decision,
            decided_by=approval.decided_by,
            decided_at=approval.decided_at,
            expires_at=expires_at,
            phone_snapshot=approval.phone_snapshot,
            call_plan_snapshot=approval.call_plan_snapshot,
            note=approval.note,
        )

    @application.post(
        "/api/v1/call-plans/{plan_id}/status",
        response_model=CallPlanRecord,
        tags=["phone-approval"],
    )
    async def update_call_status(
        plan_id: UUID,
        payload: CallPlanStatusUpdate,
        session: SessionDep,
        admin_actor: Annotated[str, Header(alias="X-Admin-Actor", min_length=1, max_length=120)],
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        if not admin_actor.strip():
            raise HTTPException(status_code=422, detail="X-Admin-Actor must not be blank")
        if admin_actor.strip() != principal.subject:
            raise HTTPException(status_code=403, detail="X-Admin-Actor does not match authenticated administrator")
        if payload.status not in {
            CallApprovalStatus.CALLING,
            CallApprovalStatus.CALL_COMPLETED,
            CallApprovalStatus.CALL_FAILED,
        }:
            raise HTTPException(status_code=422, detail="Only call progress and outcome statuses are accepted")
        found = PhoneCallRepository(session).get_plan(plan_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Call plan not found")
        try:
            return PhoneCallRepository(session).update_status(
                *found, payload.status.value, principal.subject, payload.note
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post(
        "/api/v1/admin/reservations/{reservation_id}/phone-call",
        response_model=PhoneCallRecord,
        tags=["phone-calls"],
    )
    async def start_phone_call(
        reservation_id: UUID,
        payload: PhoneCallCreateRequest,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        try:
            client = build_twilio_client(active_settings)
            service = TwilioCallService(session, active_settings, client)
            return await service.start(
                reservation_id,
                payload.idempotency_key,
                principal.subject,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (PhoneCallConflict, PhoneCallPreconditionFailed) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except TwilioUnavailable as exc:
            raise HTTPException(
                status_code=503, detail="Phone calling is not available"
            ) from exc

    @application.get(
        "/api/v1/admin/reservations/{reservation_id}/phone-call",
        response_model=PhoneCallRecord,
        tags=["phone-calls"],
    )
    async def get_phone_call(
        reservation_id: UUID,
        session: SessionDep,
        _: Annotated[Principal, Depends(require_admin)],
    ):
        repository = TwilioCallRepository(session)
        row = repository.get_by_reservation(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Phone call not found")
        return to_phone_call_record(row, repository.business_name_for_call(row))

    @application.get(
        "/api/v1/assistant/reservations/{reservation_id}/phone-call",
        response_model=PhoneCallOwnerRecord,
        tags=["assistant"],
    )
    async def assistant_get_phone_call(
        reservation_id: UUID,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_assistant_user)],
    ):
        reservation = ReservationRepository(session).get(
            reservation_id, owner_id=principal.subject
        )
        if reservation is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        repository = TwilioCallRepository(session)
        row = repository.get_by_reservation(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Phone call not found")
        plan = session.get(PhoneCallPlanRow, row.call_plan_id)
        if plan is None or plan.entity is None:
            raise HTTPException(status_code=409, detail="Phone call details are unavailable")
        return to_phone_call_owner_record(
            row, plan.entity.name, reservation, plan.language
        )

    def enqueue_telegram_call_notifications(session: Session, call_id: UUID) -> None:
        if not active_settings.telegram_enabled:
            return
        call_repository = TwilioCallRepository(session)
        call_row = call_repository.get_by_id(call_id)
        terminal_statuses = {
            "completed",
            "no_answer",
            "busy",
            "failed",
            "cancelled",
            "requires_review",
        }
        if call_row is None or call_row.status not in terminal_statuses:
            return
        reservation = session.get(ReservationRow, call_row.reservation_id)
        if reservation is None or not reservation.owner_id:
            return
        plan = session.get(PhoneCallPlanRow, call_row.call_plan_id)
        owner_record = (
            to_phone_call_owner_record(
                call_row, plan.entity.name, reservation, plan.language
            )
            if plan is not None and plan.entity is not None
            else None
        )
        event_key = f"phone-call:{call_row.id}:terminal:{call_row.status}"
        user_chat_id = next(
            (
                telegram_user_id
                for telegram_user_id, subject in active_settings.telegram_user_subjects.items()
                if subject == reservation.owner_id
            ),
            None,
        )
        if owner_record is not None:
            confirmation = (
                "있음" if owner_record.booking_confirmed is True else "없음 또는 미확인"
            )
            user_message = (
                f"업체 전화 결과가 기록되었습니다. 예약 ID: {reservation.id}\n"
                f"통화 상태: {owner_record.status.value}\n"
                f"업체 응답: {owner_record.outcome_summary}\n"
                f"업체의 명시적 확정 답변 기록: {confirmation}\n"
                f"다음 조치: {owner_record.next_action}"
            )
            if owner_record.reservation_reference:
                user_message += f"\n예약번호: {owner_record.reservation_reference}"
        else:
            user_message = (
                f"업체 전화가 종료되었습니다. 예약 ID: {reservation.id}. "
                "상세 결과는 관리자에게 확인해 주세요."
            )
        outbox = NotificationOutbox(session)
        if user_chat_id is not None:
            outbox.enqueue(f"{event_key}:user", [user_chat_id], user_message)
        outbox.enqueue(
            f"{event_key}:admin",
            active_settings.telegram_admin_chat_ids,
            f"전화 작업이 종료되었습니다. 예약 ID: {reservation.id}; "
            f"통화 상태: {call_row.status}; 관리자 검토가 필요할 수 있습니다.",
        )
        session.commit()

    async def verified_twilio_params(request: Request) -> tuple[dict[str, str], str]:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16_384:
                raise HTTPException(status_code=413, detail="Webhook request is too large")
            body.extend(chunk)
        try:
            params = parse_twilio_form(bytes(body))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid webhook request") from exc
        signature = request.headers.get("X-Twilio-Signature")
        base_url = active_settings.twilio_webhook_public_base_url.rstrip("/")
        if not base_url or not active_settings.twilio_auth_token:
            raise HTTPException(
                status_code=503, detail="Webhook signature verification is unavailable"
            )
        canonical_url = f"{base_url}{request.url.path}"
        if request.url.query:
            canonical_url = f"{canonical_url}?{request.url.query}"
        try:
            valid = verify_twilio_signature(
                active_settings.twilio_auth_token,
                canonical_url,
                params,
                signature,
            )
        except SignatureVerifierUnavailable as exc:
            raise HTTPException(
                status_code=503, detail="Webhook signature verification is unavailable"
            ) from exc
        if not valid:
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")
        return params, callback_event_key(
            active_settings.twilio_auth_token,
            f"{request.url.path}?{request.url.query}" if request.url.query else request.url.path,
            params,
        )

    @application.post(
        "/api/v1/webhooks/twilio/status/{call_id}",
        status_code=204,
        tags=["phone-call-webhooks"],
    )
    async def twilio_status_webhook(
        call_id: UUID,
        request: Request,
        session: SessionDep,
    ):
        params, event_key = await verified_twilio_params(request)
        call_sid = params.get("CallSid")
        provider_status = params.get("CallStatus")
        if not call_sid or not provider_status:
            raise HTTPException(status_code=422, detail="Webhook fields are incomplete")
        try:
            TwilioCallService(session, active_settings).apply_status_callback(
                call_id, call_sid, provider_status, event_key
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail="Phone call not found") from exc
        except PhoneCallPreconditionFailed as exc:
            raise HTTPException(
                status_code=409, detail="Webhook does not match an active call"
            ) from exc
        enqueue_telegram_call_notifications(session, call_id)
        return Response(status_code=204)

    async def handle_twilio_voice(
        call_id: UUID, request: Request, session: Session
    ) -> Response:
        params, event_key = await verified_twilio_params(request)
        call_sid = params.get("CallSid")
        if not call_sid:
            raise HTTPException(status_code=422, detail="Webhook fields are incomplete")
        try:
            twiml = TwilioCallService(session, active_settings).voice_turn(
                call_id,
                call_sid,
                event_key,
                params.get("SpeechResult"),
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail="Phone call not found") from exc
        except PhoneCallPreconditionFailed as exc:
            raise HTTPException(
                status_code=409, detail="Webhook does not match an active call"
            ) from exc
        return Response(content=twiml, media_type="application/xml")

    @application.post(
        "/api/v1/webhooks/twilio/voice/{call_id}",
        tags=["phone-call-webhooks"],
    )
    async def twilio_voice_webhook(
        call_id: UUID,
        request: Request,
        session: SessionDep,
    ):
        return await handle_twilio_voice(call_id, request, session)

    @application.post(
        "/api/v1/webhooks/twilio/voice/{call_id}/gather",
        tags=["phone-call-webhooks"],
    )
    async def twilio_voice_gather_webhook(
        call_id: UUID,
        request: Request,
        session: SessionDep,
    ):
        return await handle_twilio_voice(call_id, request, session)

    @application.post("/api/v1/reservations/{reservation_id}/transition", response_model=ReservationRecord)
    async def transition_reservation(
        reservation_id: UUID,
        payload: StateTransition,
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        repository = ReservationRepository(session)
        row = repository.get(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        current = ReservationStatus(row.status)
        if not can_transition(current, payload.status):
            raise HTTPException(status_code=409, detail="Transition is not allowed; confirmation requires evidence")
        try:
            record = repository.transition(
                row, payload.status, principal.subject, payload.note
            )
            enqueue_reservation_status_notification(session, reservation_id)
            return record
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/api/v1/reservations/{reservation_id}/evidence", response_model=ReservationRecord)
    async def add_evidence(
        reservation_id: UUID,
        request: Request,
        source: Annotated[str, Query(min_length=1, max_length=120)],
        reference: Annotated[str, Query(min_length=1, max_length=240)],
        sha256: Annotated[str, Query(min_length=64, max_length=64)],
        session: SessionDep,
        principal: Annotated[Principal, Depends(require_admin)],
    ):
        repository = ReservationRepository(session)
        row = repository.get(reservation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reservation not found")
        current = ReservationStatus(row.status)
        accepted_states = {
            ReservationStatus.SUBMITTED,
            ReservationStatus.PENDING_CONFIRMATION,
            ReservationStatus.UNKNOWN,
        }
        if current == ReservationStatus.CANCEL_REQUESTED:
            pass  # The verified file below is recorded as cancellation evidence.
        elif current not in accepted_states:
            raise HTTPException(status_code=409, detail="Reservation is not awaiting confirmation")
        artifact_key, byte_count = await verify_and_store_evidence(
            request.stream(),
            sha256,
            active_settings.evidence_dir,
            reservation_id,
            active_settings.evidence_max_bytes,
        )
        evidence = ConfirmationEvidence(
            source=source,
            reference=reference,
            evidence_hash=sha256.lower(),
            artifact_key=artifact_key,
            verified_at=datetime.now(timezone.utc),
            metadata={"size_bytes": byte_count},
        )
        try:
            record = repository.add_confirmation_evidence(
                row, evidence, principal.subject
            )
            enqueue_reservation_status_notification(session, reservation_id)
            return record
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/api/v1/rail/timetable", tags=["rail"])
    async def rail_timetable(
        origin: Annotated[str, Query(min_length=1, max_length=100)],
        destination: Annotated[str, Query(min_length=1, max_length=100)],
        travel_date: date,
        provider: RailProvider = RailProvider.KORAIL,
        departure_time: time | None = None,
        passengers: Annotated[int, Query(ge=1, le=50)] = 1,
        seat_preference: RailSeatPreference = RailSeatPreference.ANY,
        _: Principal = Depends(require_user),
    ):
        if origin.strip().casefold() == destination.strip().casefold():
            raise HTTPException(status_code=422, detail="Origin and destination must differ")
        if travel_date < datetime.now(ZoneInfo("Asia/Seoul")).date():
            raise HTTPException(status_code=422, detail="Travel date must not be in the past")
        query = TimetableQuery(
            origin,
            destination,
            travel_date,
            departure_time=departure_time,
            passengers=passengers,
            seat_preference=seat_preference,
        )
        reservation_type = (
            ReservationType.RAIL_SRT if provider == RailProvider.SR else ReservationType.RAIL_KORAIL
        )
        try:
            result = await application.state.adapters[reservation_type].search(
                {
                    "origin": origin,
                    "destination": destination,
                    "travel_date": travel_date,
                    "departure_time": departure_time,
                    "passengers": passengers,
                    "seat_preference": seat_preference,
                }
            )
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Rail search details are invalid") from exc
        except TimetableProviderError as exc:
            raise HTTPException(status_code=502, detail="Configured timetable search failed") from exc
        return {
            **result.data,
            "integration_state": result.integration_state,
            "live_data": result.live_data,
            "external_request_sent": result.external_request_sent,
            "provider": provider,
            "query": query,
        }

    return application


app = create_app()
