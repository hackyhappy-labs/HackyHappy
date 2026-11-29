import hashlib
import json
import re
from datetime import date, datetime, time, timezone
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator

from .phones import normalize_phone_number


class ReservationKind(StrEnum):
    GENERAL = "general"
    RAIL = "rail"


class ReservationType(StrEnum):
    HOTEL = "hotel"
    RESTAURANT = "restaurant"
    HOSPITAL = "hospital"
    RAIL_KORAIL = "rail_korail"
    RAIL_SRT = "rail_srt"
    OTHER = "other"


class ProviderSelection(BaseModel):
    reservation_type: ReservationType
    source: Literal[
        "naver_local_search",
        "hira_hospital_directory",
        "korail_openapi_run_plan",
    ]
    name: str = Field(min_length=1, max_length=160)
    address: str | None = Field(default=None, max_length=240)
    telephone: str | None = Field(default=None, max_length=32)
    directory_url: AnyHttpUrl | None = None
    homepage_url: AnyHttpUrl | None = None
    selected_data: dict[str, Any] = Field(default_factory=dict)
    candidate_id: str = Field(default="", pattern=r"^([a-f0-9]{64})?$")
    verification_status: Literal["unverified"] = "unverified"

    @field_validator("name", "address", "telephone", mode="before")
    @classmethod
    def trim_selection_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("selected_data")
    @classmethod
    def bound_selected_data(cls, value: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > 8192:
            raise ValueError("selected provider data exceeds the allowed size")
        return value

    @model_validator(mode="after")
    def validate_candidate_id(self):
        candidate = self.model_dump(
            mode="json",
            exclude={"candidate_id"},
        )
        canonical = json.dumps(
            candidate, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if self.candidate_id and self.candidate_id != expected:
            raise ValueError("candidate_id does not match the selected result")
        self.candidate_id = expected
        return self


class RailSeatPreference(StrEnum):
    ANY = "any"
    WINDOW = "window"
    AISLE = "aisle"
    FORWARD = "forward"
    QUIET = "quiet"


class BusinessType(StrEnum):
    HOTEL = "hotel"
    RESTAURANT = "restaurant"
    HOSPITAL = "hospital"
    OTHER = "other"


class PhoneSourceType(StrEnum):
    MANUAL = "manual"
    AUTO_SEARCH = "auto_search"


class CallApprovalStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    CALL_PLAN_READY = "call_plan_ready"
    AWAITING_ADMIN_APPROVAL = "awaiting_admin_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"
    CALLING = "calling"
    CALL_COMPLETED = "call_completed"
    CALL_FAILED = "call_failed"
    CALL_REQUIRES_REVIEW = "call_requires_review"
    EXPIRED = "expired"


class CallLanguage(StrEnum):
    KOREAN = "ko-KR"
    ENGLISH = "en-US"
    JAPANESE = "ja-JP"
    CHINESE = "zh-CN"


class PhoneCallStatus(StrEnum):
    QUEUED = "queued"
    INITIATED = "initiated"
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REQUIRES_REVIEW = "requires_review"


class PhoneCallAvailability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class ProviderOperationType(StrEnum):
    SUBMIT = "submit"
    CHANGE = "change"
    CANCEL = "cancel"


class ProviderOperationStatus(StrEnum):
    QUEUED = "queued"
    DISPATCHING = "dispatching"
    NOT_CONNECTED = "not_connected"
    SUBMITTED = "submitted"
    PENDING_CONFIRMATION = "pending_confirmation"
    FAILED = "failed"
    UNKNOWN = "unknown"
    COMPLETED = "completed"


class ProviderResultStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class BusinessEntityCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone_number: str = Field(min_length=7, max_length=32)
    address_or_region: str = Field(min_length=1, max_length=240)
    business_type: BusinessType
    phone_source_type: PhoneSourceType = PhoneSourceType.MANUAL
    phone_source: str | None = Field(default=None, max_length=240)
    search_source_url: AnyHttpUrl | None = None
    searched_at: datetime | None = None
    admin_verified: bool = False

    @field_validator("name", "address_or_region", "phone_source", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("phone_number")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @field_validator("searched_at")
    @classmethod
    def search_time_is_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("searched_at must include a timezone")
        return value

    @model_validator(mode="after")
    def validate_source_fields(self):
        if self.phone_source_type == PhoneSourceType.MANUAL:
            if not self.phone_source:
                raise ValueError("phone_source is required for manually entered numbers")
            if self.search_source_url or self.searched_at:
                raise ValueError("search fields are only valid for auto_search records")
            self.admin_verified = True
        else:
            if not self.search_source_url or not self.searched_at:
                raise ValueError("auto_search records require search_source_url and searched_at")
            self.admin_verified = False
        return self


class BusinessEntityRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    phone_number: str
    address_or_region: str
    business_type: BusinessType
    phone_source_type: PhoneSourceType
    phone_source: str | None = None
    search_source_url: str | None = None
    searched_at: datetime | None = None
    admin_verified: bool
    created_at: datetime

    @field_validator("searched_at", "created_at")
    @classmethod
    def output_datetimes_are_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class HotelReservationRequest(BaseModel):
    hotel_name: str = Field(min_length=1, max_length=160)
    phone_number: str = Field(min_length=7, max_length=32)
    checkin_date: date
    checkout_date: date
    guests: int = Field(ge=1, le=50)
    rooms: int = Field(ge=1, le=20)
    room_type: str = Field(min_length=1, max_length=120)
    breakfast: bool
    budget_ceiling: int = Field(gt=0, le=100_000_000)
    special_requests: str = Field(default="", max_length=2000)

    @field_validator("hotel_name", "room_type", "special_requests", mode="before")
    @classmethod
    def trim_hotel_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("phone_number")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.checkout_date <= self.checkin_date:
            raise ValueError("checkout_date must be after checkin_date")
        return self


class RailReservationDetails(BaseModel):
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    travel_date: date
    departure_time: time | None = None
    passengers: int = Field(default=1, ge=1, le=50)
    seat_preference: RailSeatPreference = RailSeatPreference.ANY

    @field_validator("origin", "destination")
    @classmethod
    def trim_station(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("station name must not be blank")
        return value

    @model_validator(mode="after")
    def stations_must_differ(self):
        if self.origin.casefold() == self.destination.casefold():
            raise ValueError("origin and destination must be different")
        korea_today = datetime.now(ZoneInfo("Asia/Seoul")).date()
        if self.travel_date < korea_today:
            raise ValueError("travel_date must not be in the past")
        return self


class ReservationStatus(StrEnum):
    DRAFT = "draft"
    SEARCHED = "searched"
    AWAITING_ADMIN = "awaiting_admin"
    SUBMITTED = "submitted"
    PENDING_CONFIRMATION = "pending_confirmation"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    UNKNOWN = "unknown"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELLED = "cancelled"


class ReservationCreate(BaseModel):
    kind: ReservationKind | None = None
    reservation_type: ReservationType | None = None
    provider: str = Field(default="", max_length=80)
    business_type: BusinessType = BusinessType.OTHER
    entity_id: UUID | None = None
    hotel_request: HotelReservationRequest | None = None
    rail_request: RailReservationDetails | None = None
    user_request: str = Field(default="", max_length=4000)
    reservation_details: dict[str, Any] | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @field_validator("provider")
    @classmethod
    def trim_provider(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_business_request(self):
        explicit_type = self.reservation_type
        if self.reservation_type is None:
            if self.kind is None:
                raise ValueError("kind or reservation_type is required")
            if self.kind == ReservationKind.RAIL:
                provider = self.provider.casefold()
                self.reservation_type = (
                    ReservationType.RAIL_SRT
                    if provider in {"srt", "sr"}
                    else ReservationType.RAIL_KORAIL
                )
            else:
                self.reservation_type = {
                    BusinessType.HOTEL: ReservationType.HOTEL,
                    BusinessType.RESTAURANT: ReservationType.RESTAURANT,
                    BusinessType.HOSPITAL: ReservationType.HOSPITAL,
                    BusinessType.OTHER: ReservationType.OTHER,
                }[self.business_type]

        rail_type = self.reservation_type in {
            ReservationType.RAIL_KORAIL,
            ReservationType.RAIL_SRT,
        }
        expected_kind = ReservationKind.RAIL if rail_type else ReservationKind.GENERAL
        if self.kind is not None and self.kind != expected_kind:
            raise ValueError("kind conflicts with reservation_type")
        self.kind = expected_kind

        type_business = {
            ReservationType.HOTEL: BusinessType.HOTEL,
            ReservationType.RESTAURANT: BusinessType.RESTAURANT,
            ReservationType.HOSPITAL: BusinessType.HOSPITAL,
            ReservationType.RAIL_KORAIL: BusinessType.OTHER,
            ReservationType.RAIL_SRT: BusinessType.OTHER,
            ReservationType.OTHER: BusinessType.OTHER,
        }[self.reservation_type]
        if self.business_type not in {BusinessType.OTHER, type_business}:
            raise ValueError("business_type conflicts with reservation_type")
        self.business_type = type_business

        if rail_type:
            required_provider = "srt" if self.reservation_type == ReservationType.RAIL_SRT else "korail"
            if self.provider and self.provider.casefold() not in {required_provider, "sr" if required_provider == "srt" else "korail"}:
                raise ValueError("provider conflicts with reservation_type")
            self.provider = required_provider
        elif not self.provider:
            self.provider = (
                self.hotel_request.hotel_name
                if self.hotel_request
                else self.reservation_type.value
            )

        if self.hotel_request is not None:
            if self.reservation_type != ReservationType.HOTEL:
                raise ValueError("hotel_request requires kind=general and business_type=hotel")
            structured = self.hotel_request.model_dump(mode="json")
            if self.reservation_details is not None and self.reservation_details != structured:
                raise ValueError("reservation_details conflicts with hotel_request")
            self.reservation_details = structured
        elif self.reservation_type == ReservationType.HOTEL:
            candidate = self.reservation_details or self.details
            try:
                self.hotel_request = HotelReservationRequest.model_validate(candidate)
            except Exception as exc:
                raise ValueError("hotel reservations require valid structured hotel_request details") from exc

        if self.rail_request is not None and not rail_type:
            raise ValueError("rail_request requires a rail reservation_type")
        if self.rail_request is not None:
            structured = self.rail_request.model_dump(mode="json")
            if self.reservation_details is not None and self.reservation_details != structured:
                raise ValueError("reservation_details conflicts with rail_request")
            self.reservation_details = structured
        if rail_type and self.rail_request is None:
            candidate = self.reservation_details or self.details
            if candidate:
                try:
                    self.rail_request = RailReservationDetails.model_validate(candidate)
                except Exception as exc:
                    if explicit_type is not None:
                        raise ValueError("rail reservation_type requires valid structured rail_request details") from exc
            elif explicit_type is not None:
                raise ValueError("rail reservation_type requires structured rail_request details")

        if self.reservation_details is None:
            if self.hotel_request is not None:
                self.reservation_details = self.hotel_request.model_dump(mode="json")
            elif self.rail_request is not None:
                self.reservation_details = self.rail_request.model_dump(mode="json")
            else:
                self.reservation_details = self.details
        return self


class ReservationRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    reservation_id: UUID | None = None
    owner_id: str | None = None
    kind: ReservationKind
    reservation_type: ReservationType = ReservationType.OTHER
    provider: str
    status: ReservationStatus = ReservationStatus.DRAFT
    reservation_status: ReservationStatus = ReservationStatus.DRAFT
    business_type: BusinessType = BusinessType.OTHER
    entity_id: UUID | None = None
    hotel_request: HotelReservationRequest | None = None
    rail_request: RailReservationDetails | None = None
    user_request: str = ""
    reservation_details: dict[str, Any] = Field(default_factory=dict)
    approval_status: CallApprovalStatus = CallApprovalStatus.NOT_REQUESTED
    phone_approval_status: CallApprovalStatus = CallApprovalStatus.NOT_REQUESTED
    details: dict[str, Any]
    confirmation_evidence: dict[str, Any] | None = None
    cancellation_evidence: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("created_at", "updated_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class StateTransition(BaseModel):
    status: ReservationStatus
    note: str | None = Field(default=None, max_length=1000)


class ReservationUpdate(BaseModel):
    user_request: str | None = Field(default=None, max_length=4000)
    reservation_details: dict[str, Any] | None = None

    @field_validator("user_request")
    @classmethod
    def trim_user_request(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @model_validator(mode="after")
    def require_supported_fields(self):
        if not self.model_fields_set:
            raise ValueError("at least one reservation field must be supplied")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("reservation fields must not be null")
        return self


class ReservationCancelRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class ConfirmationEvidence(BaseModel):
    source: str = Field(min_length=1, max_length=120)
    reference: str = Field(min_length=1, max_length=240)
    evidence_hash: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    artifact_key: str = Field(min_length=1, max_length=240)
    verified_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("verified_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("verified_at must include a timezone")
        return value


class ReservationResponse(ReservationRecord):
    pass


class CallPlanCreate(BaseModel):
    entity_id: UUID
    reservation_id: UUID
    reservation_inquiry: str = Field(min_length=1, max_length=2000)
    call_script: str = Field(min_length=1, max_length=8000)
    questions: list[str] = Field(min_length=1, max_length=30)
    price_and_condition_limits: str = Field(min_length=1, max_length=2000)
    accept_alternatives: bool = False
    language: CallLanguage = CallLanguage.KOREAN

    @field_validator("reservation_inquiry", "call_script", "price_and_condition_limits")
    @classmethod
    def trim_plan_text(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("call plan text fields must not be blank")
        return trimmed

    @field_validator("questions")
    @classmethod
    def trim_questions(cls, value: list[str]) -> list[str]:
        questions = [question.strip() for question in value]
        if any(not question for question in questions):
            raise ValueError("questions must not contain blank entries")
        return questions

    @model_validator(mode="after")
    def reject_sensitive_data_requests(self):
        safety_pattern = re.compile(
            r"카드\s*번호|신용\s*카드|비밀번호|인증번호|일회용\s*비밀번호|"
            r"cvc|cvv|otp|credit\s*card|card\s*number|password|one[- ]time\s+"
            r"(?:password|code)|security\s+code|暗証番号|カード番号|"
            r"验证码|银行卡密码|信用卡号|一次性密码",
            re.IGNORECASE,
        )
        content = [
            self.reservation_inquiry,
            self.call_script,
            self.price_and_condition_limits,
            *self.questions,
        ]
        if any(safety_pattern.search(value) for value in content):
            raise ValueError("call plans must not request payment credentials or verification codes")
        return self


class CallPlanRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    entity_id: UUID
    reservation_id: UUID | None = None
    business_name: str
    phone_number: str
    reservation_inquiry: str
    call_script: str
    questions: list[str]
    price_and_condition_limits: str
    accept_alternatives: bool
    language: CallLanguage = CallLanguage.KOREAN
    status: CallApprovalStatus
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def call_plan_datetimes_are_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class ApprovalDecisionRequest(BaseModel):
    decision: ApprovalDecision
    note: str | None = Field(default=None, max_length=1000)


class ApprovalRevocationRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class PhoneApprovalRecord(BaseModel):
    call_plan_id: UUID
    decision: ApprovalDecision
    decided_by: str
    decided_at: datetime
    expires_at: datetime | None = None
    phone_snapshot: str
    call_plan_snapshot: dict[str, Any]
    note: str | None = None

    @field_validator("decided_at", "expires_at")
    @classmethod
    def decision_datetime_is_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class BusinessPhoneVerification(BaseModel):
    verified: bool
    note: str | None = Field(default=None, max_length=1000)


class CallPlanStatusUpdate(BaseModel):
    status: CallApprovalStatus
    note: str | None = Field(default=None, max_length=1000)


class PhoneCallCreateRequest(BaseModel):
    idempotency_key: str = Field(min_length=16, max_length=128)

    @field_validator("idempotency_key")
    @classmethod
    def trim_idempotency_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("idempotency_key must not be blank")
        return value


class PhoneCallRecord(BaseModel):
    id: UUID
    reservation_id: UUID
    call_plan_id: UUID
    business_name: str | None = None
    call_sid: str | None = None
    status: PhoneCallStatus
    provider_status: str | None = None
    created_at: datetime
    initiated_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    availability: PhoneCallAvailability = PhoneCallAvailability.UNKNOWN
    booking_confirmed: bool | None = None
    alternative_schedule: str | None = None
    reservation_reference: str | None = None
    requires_review: bool = False
    failure_code: str | None = None
    external_request_sent: bool = False
    outcome_summary: str | None = None


class PhoneCallOwnerRecord(BaseModel):
    id: UUID
    reservation_id: UUID
    business_name: str
    status: PhoneCallStatus
    reservation_status: ReservationStatus
    created_at: datetime
    initiated_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    availability: PhoneCallAvailability = PhoneCallAvailability.UNKNOWN
    booking_confirmed: bool | None = None
    alternative_schedule: str | None = None
    reservation_reference: str | None = None
    requires_review: bool = False
    outcome_summary: str
    next_action: str
    evidence_status: str
    admin_review_status: str

    @model_validator(mode="after")
    def hide_unconfirmed_reference(self):
        if self.booking_confirmed is not True:
            self.reservation_reference = None
        return self


class AdapterProcessResultRequest(BaseModel):
    result: dict[str, Any]


class ProviderOperationApprovalRequest(BaseModel):
    operation: ProviderOperationType
    decision: ApprovalDecision
    idempotency_key: str = Field(min_length=16, max_length=128)
    target_operation_id: UUID | None = None
    change_request: dict[str, Any] = Field(default_factory=dict)

    @field_validator("idempotency_key")
    @classmethod
    def trim_provider_approval_key(cls, value: str) -> str:
        value = value.strip()
        if not 16 <= len(value) <= 128:
            raise ValueError("idempotency_key must contain 16 to 128 characters")
        return value

    @model_validator(mode="after")
    def validate_provider_operation(self):
        if self.operation == ProviderOperationType.SUBMIT:
            if self.target_operation_id is not None or self.change_request:
                raise ValueError("submit approval does not accept a target or change request")
        elif self.operation == ProviderOperationType.CANCEL:
            if self.target_operation_id is None or self.change_request:
                raise ValueError("cancel approval requires a target operation")
        elif self.operation == ProviderOperationType.CHANGE:
            if self.target_operation_id is None or not self.change_request:
                raise ValueError("change approval requires a target and change request")
        return self

    @field_validator("change_request")
    @classmethod
    def bound_change_request(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > 8192:
            raise ValueError("change_request is too large")
        return value


class ProviderOperationStartRequest(BaseModel):
    approval_id: UUID
    idempotency_key: str = Field(min_length=16, max_length=128)

    @field_validator("idempotency_key")
    @classmethod
    def trim_provider_operation_key(cls, value: str) -> str:
        value = value.strip()
        if not 16 <= len(value) <= 128:
            raise ValueError("idempotency_key must contain 16 to 128 characters")
        return value


class ProviderOperationResultRequest(BaseModel):
    status: ProviderResultStatus
    provider_reference: str | None = Field(default=None, max_length=240)
    reservation_number: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=1000)

    @field_validator("provider_reference", "reservation_number", "summary")
    @classmethod
    def trim_provider_result_text(cls, value: str | None) -> str | None:
        return (value.strip() or None) if value is not None else None


class ProviderOperationRecord(BaseModel):
    id: UUID
    reservation_id: UUID
    approval_id: UUID
    operation: ProviderOperationType
    status: ProviderOperationStatus
    attempt: int
    provider_status: ProviderResultStatus | None = None
    provider_reference: str | None = None
    reservation_number: str | None = None
    summary: str | None = None
    external_request_sent: bool | None = False
    failure_code: str | None = None
    evidence: ConfirmationEvidence | None = None
    created_at: datetime
    updated_at: datetime
