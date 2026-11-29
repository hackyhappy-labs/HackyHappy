"""Common, deliberately offline reservation adapter contracts.

Adapters prepare work for the existing reservation engine. They never persist a
reservation or mark it confirmed; confirmation remains behind evidence review.
"""

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field, field_validator, model_validator
from zoneinfo import ZoneInfo

from ..domain.models import RailReservationDetails, ReservationType
from ..domain.phones import normalize_phone_number
from .directories import (
    HiraHospitalDirectoryProvider,
    NaverLocalSearchProvider,
)
from .rail import (
    KorailRunPlanProvider,
    MockTimetableProvider,
    RailProvider,
    TimetableQuery,
)


class AdapterOperation(StrEnum):
    SEARCH = "search"
    VALIDATE = "validate"
    NORMALIZE = "normalize"
    CHECK_AVAILABILITY = "check_availability"
    PREPARE_REQUEST = "prepare_request"
    SUBMIT = "submit"
    GET_STATUS = "get_status"
    CHANGE = "change"
    CANCEL = "cancel"
    PROCESS_RESULT = "process_result"


class IntegrationState(StrEnum):
    LIVE = "live"
    MOCK = "mock"
    NOT_CONNECTED = "not_connected"


@dataclass(frozen=True)
class AdapterCapabilities:
    """Declared operation support. Support does not imply a live integration."""

    search: bool = False
    validate: bool = True
    normalize: bool = True
    check_availability: bool = False
    submit: bool = False
    get_status: bool = False
    change: bool = False
    cancel: bool = False
    process_result: bool = True


class AdapterResult(BaseModel):
    reservation_type: ReservationType
    operation: AdapterOperation
    integration_state: IntegrationState
    live_data: bool = False
    external_request_sent: bool = False
    supported: bool = True
    data: dict[str, Any]


class ReservationAdapter(Protocol):
    reservation_type: ReservationType
    capabilities: AdapterCapabilities

    def validate(self, reservation_details: dict[str, Any]) -> dict[str, Any]: ...

    def normalize(self, reservation_details: dict[str, Any]) -> dict[str, Any]: ...

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult: ...

    async def check_availability(self, reservation_details: dict[str, Any]) -> AdapterResult: ...

    async def prepare_request(self, reservation_details: dict[str, Any]) -> AdapterResult: ...

    async def submit(
        self, reservation_details: dict[str, Any], idempotency_key: str | None = None
    ) -> AdapterResult: ...

    async def get_status(self, reference: str) -> AdapterResult: ...

    async def change(
        self, reference: str, changes: dict[str, Any], idempotency_key: str | None = None
    ) -> AdapterResult: ...

    async def cancel(
        self, reference: str, idempotency_key: str | None = None
    ) -> AdapterResult: ...

    async def process_result(self, result: dict[str, Any]) -> AdapterResult: ...


class _HotelDetails(BaseModel):
    hotel_name: str = Field(min_length=1, max_length=160)
    phone_number: str
    checkin_date: date
    checkout_date: date
    guests: int = Field(ge=1, le=50)
    rooms: int = Field(ge=1, le=20)
    room_type: str = Field(min_length=1, max_length=120)
    breakfast: bool
    budget_ceiling: int = Field(gt=0, le=100_000_000)
    special_requests: str = Field(default="", max_length=2000)

    @field_validator("phone_number")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @field_validator("hotel_name", "room_type", mode="before")
    @classmethod
    def trim(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def ordered_dates(self):
        if self.checkout_date <= self.checkin_date:
            raise ValueError("checkout_date must be after checkin_date")
        if self.checkin_date < datetime.now(ZoneInfo("Asia/Seoul")).date():
            raise ValueError("checkin_date must not be in the past")
        return self


class _RestaurantDetails(BaseModel):
    restaurant_name: str = Field(min_length=1, max_length=160)
    reservation_date: date
    reservation_time: time
    party_size: int = Field(ge=1, le=50)
    reserver_name: str = Field(min_length=1, max_length=120)
    phone_number: str
    special_requests: str = Field(default="", max_length=2000)

    @field_validator("phone_number")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @model_validator(mode="after")
    def date_is_current_or_future(self):
        if self.reservation_date < datetime.now(ZoneInfo("Asia/Seoul")).date():
            raise ValueError("reservation_date must not be in the past")
        return self


class _HospitalDetails(BaseModel):
    hospital_name: str = Field(min_length=1, max_length=160)
    appointment_date: date
    appointment_time: time
    department: str = Field(min_length=1, max_length=120)
    reserver_name: str = Field(min_length=1, max_length=120)
    phone_number: str
    special_requests: str = Field(default="", max_length=1000)

    @field_validator("phone_number")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @model_validator(mode="after")
    def date_is_current_or_future(self):
        if self.appointment_date < datetime.now(ZoneInfo("Asia/Seoul")).date():
            raise ValueError("appointment_date must not be in the past")
        return self


_DETAIL_MODELS: dict[ReservationType, type[BaseModel]] = {
    ReservationType.HOTEL: _HotelDetails,
    ReservationType.RESTAURANT: _RestaurantDetails,
    ReservationType.HOSPITAL: _HospitalDetails,
    ReservationType.RAIL_KORAIL: RailReservationDetails,
    ReservationType.RAIL_SRT: RailReservationDetails,
}


class NotConnectedAdapter:
    """Manual workflow adapter. All remote operations are explicitly unavailable."""

    capabilities = AdapterCapabilities()

    def __init__(self, reservation_type: ReservationType):
        self.reservation_type = reservation_type
        self.integration_state = IntegrationState.NOT_CONNECTED

    def validate(self, reservation_details: dict[str, Any]) -> dict[str, Any]:
        model = _DETAIL_MODELS.get(self.reservation_type)
        if model is None:
            return dict(reservation_details)
        return model.model_validate(reservation_details).model_dump(mode="json")

    def normalize(self, reservation_details: dict[str, Any]) -> dict[str, Any]:
        return self.validate(reservation_details)

    def _unsupported(self, operation: AdapterOperation, message: str) -> AdapterResult:
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=operation,
            integration_state=IntegrationState.NOT_CONNECTED,
            supported=False,
            external_request_sent=False,
            data={"message": message, "manual_processing_required": True},
        )

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult:
        return self._unsupported(AdapterOperation.SEARCH, "No search provider is connected.")

    async def check_availability(self, reservation_details: dict[str, Any]) -> AdapterResult:
        return self._unsupported(AdapterOperation.CHECK_AVAILABILITY, "Availability must be confirmed manually.")

    async def prepare_request(self, reservation_details: dict[str, Any]) -> AdapterResult:
        # Legacy/general records may intentionally contain partial details. The
        # strict validation method is available to callers before committing a
        # structured service request; preparation never upgrades the status.
        try:
            normalized = self.normalize(reservation_details)
            validation_complete = True
        except Exception:
            normalized = dict(reservation_details)
            validation_complete = False
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.PREPARE_REQUEST,
            integration_state=IntegrationState.NOT_CONNECTED,
            data={"prepared": True, "request": normalized, "channel": "manual", "confirmed": False,
                  "validation_complete": validation_complete},
        )

    async def submit(
        self, reservation_details: dict[str, Any], idempotency_key: str | None = None
    ) -> AdapterResult:
        return self._unsupported(AdapterOperation.SUBMIT, "No external submission was performed.")

    async def get_status(self, reference: str) -> AdapterResult:
        return self._unsupported(AdapterOperation.GET_STATUS, "External status lookup is not connected.")

    async def change(
        self, reference: str, changes: dict[str, Any], idempotency_key: str | None = None
    ) -> AdapterResult:
        return self._unsupported(AdapterOperation.CHANGE, "Changes require manual handling.")

    async def cancel(
        self, reference: str, idempotency_key: str | None = None
    ) -> AdapterResult:
        return self._unsupported(AdapterOperation.CANCEL, "Cancellation requires manual handling.")

    async def process_result(self, result: dict[str, Any]) -> AdapterResult:
        reported_status = str(result.get("status", "")).lower()
        claimed_confirmed = reported_status in {"confirmed", "booked", "ticketed"}
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.PROCESS_RESULT,
            integration_state=IntegrationState.NOT_CONNECTED,
            data={
                "received_result": result,
                "reported_status_is_unverified": reported_status if claimed_confirmed else None,
                "confirmation_evidence_required": claimed_confirmed,
                "reservation_status_changed": False,
                "reservation_number": result.get("reservation_number") if not claimed_confirmed else None,
                "evidence": None,
            },
        )


class HotelAdapter(NotConnectedAdapter):
    def __init__(
        self,
        naver_client_id: str = "",
        naver_client_secret: str = "",
    ):
        super().__init__(ReservationType.HOTEL)
        self.search_provider = (
            NaverLocalSearchProvider(naver_client_id, naver_client_secret)
            if naver_client_id and naver_client_secret
            else None
        )
        self.capabilities = AdapterCapabilities(search=self.search_provider is not None)
        if self.search_provider:
            self.integration_state = IntegrationState.LIVE

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult:
        if self.search_provider is None:
            return self._unsupported(AdapterOperation.SEARCH, "No hotel directory is connected.")
        query = _directory_search_term(reservation_details, "hotel_name")
        results = await self.search_provider.search(query)
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.SEARCH,
            integration_state=IntegrationState.LIVE,
            live_data=True,
            external_request_sent=True,
            data={
                "source": "naver_local_search",
                "live_availability": False,
                "live_booking": False,
                "results": results,
            },
        )


class RestaurantAdapter(NotConnectedAdapter):
    def __init__(
        self,
        naver_client_id: str = "",
        naver_client_secret: str = "",
    ):
        super().__init__(ReservationType.RESTAURANT)
        self.search_provider = (
            NaverLocalSearchProvider(naver_client_id, naver_client_secret)
            if naver_client_id and naver_client_secret
            else None
        )
        self.capabilities = AdapterCapabilities(search=self.search_provider is not None)
        if self.search_provider:
            self.integration_state = IntegrationState.LIVE

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult:
        if self.search_provider is None:
            return self._unsupported(AdapterOperation.SEARCH, "No restaurant directory is connected.")
        query = _directory_search_term(reservation_details, "restaurant_name")
        results = await self.search_provider.search(query)
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.SEARCH,
            integration_state=IntegrationState.LIVE,
            live_data=True,
            external_request_sent=True,
            data={
                "source": "naver_local_search",
                "live_availability": False,
                "live_booking": False,
                "results": results,
            },
        )


class HospitalAdapter(NotConnectedAdapter):
    def __init__(self, hira_service_key: str = ""):
        super().__init__(ReservationType.HOSPITAL)
        self.search_provider = (
            HiraHospitalDirectoryProvider(hira_service_key) if hira_service_key else None
        )
        self.capabilities = AdapterCapabilities(search=self.search_provider is not None)
        if self.search_provider:
            self.integration_state = IntegrationState.LIVE

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult:
        if self.search_provider is None:
            return self._unsupported(AdapterOperation.SEARCH, "No hospital directory is connected.")
        query = _directory_search_term(reservation_details, "hospital_name")
        results = await self.search_provider.search(query)
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.SEARCH,
            integration_state=IntegrationState.LIVE,
            live_data=True,
            external_request_sent=True,
            data={
                "source": "hira_hospital_directory",
                "live_availability": False,
                "live_booking": False,
                "results": results,
            },
        )


def _directory_search_term(
    reservation_details: dict[str, Any], name_field: str
) -> str:
    value = reservation_details.get("search_query") or reservation_details.get(name_field)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 300:
        raise ValueError("A valid business name search query is required")
    return value.strip()


class RailReservationAdapter(NotConnectedAdapter):
    capabilities = AdapterCapabilities(search=True)

    def __init__(
        self,
        provider: RailProvider,
        timetable_url: str = "",
        service_key: str = "",
    ):
        reservation_type = (
            ReservationType.RAIL_KORAIL if provider == RailProvider.KORAIL else ReservationType.RAIL_SRT
        )
        super().__init__(reservation_type)
        self.integration_state = IntegrationState.MOCK
        self.provider = provider
        self.timetable = MockTimetableProvider(provider)
        self.official_timetable = False
        if provider == RailProvider.KORAIL and timetable_url and service_key:
            self.timetable = KorailRunPlanProvider(timetable_url, service_key)
            self.integration_state = IntegrationState.LIVE
            self.official_timetable = True

    async def search(self, reservation_details: dict[str, Any]) -> AdapterResult:
        normalized = self.normalize(reservation_details)
        query = RailReservationDetails.model_validate(normalized)
        trains = await self.timetable.search(
            TimetableQuery(
                origin=query.origin,
                destination=query.destination,
                travel_date=query.travel_date,
                departure_time=query.departure_time,
                passengers=query.passengers,
                seat_preference=query.seat_preference,
            )
        )
        live = self.official_timetable
        return AdapterResult(
            reservation_type=self.reservation_type,
            operation=AdapterOperation.SEARCH,
            integration_state=IntegrationState.LIVE if live else IntegrationState.MOCK,
            live_data=live,
            external_request_sent=live,
            data={
                "source": "korail_openapi_run_plan" if live else "mock",
                "live_timetable": live,
                "live_inventory": False,
                "live_booking": False,
                "filters_applied": ["travel_date", "origin", "destination"] if live else [],
                "filters_not_applied": [
                    "departure_time",
                    "passengers",
                    "seat_preference",
                    "ktx_only",
                ] if live else [],
                "page": 1 if live else None,
                "page_size": 100 if live else None,
                "results_may_be_truncated": len(trains) >= 100 if live else False,
                "trains": [
                    train if isinstance(train, dict) else train.__dict__
                    for train in trains
                ],
            },
        )


class KorailReservationAdapter(RailReservationAdapter):
    def __init__(self, timetable_url: str = "", service_key: str = ""):
        super().__init__(RailProvider.KORAIL, timetable_url, service_key)


class SrtReservationAdapter(RailReservationAdapter):
    def __init__(self):
        super().__init__(RailProvider.SR)


def build_adapter_registry(
    *,
    naver_client_id: str = "",
    naver_client_secret: str = "",
    hira_service_key: str = "",
    korail_timetable_url: str = "",
    korail_service_key: str = "",
) -> dict[ReservationType, ReservationAdapter]:
    return {
        ReservationType.HOTEL: HotelAdapter(naver_client_id, naver_client_secret),
        ReservationType.RESTAURANT: RestaurantAdapter(naver_client_id, naver_client_secret),
        ReservationType.HOSPITAL: HospitalAdapter(hira_service_key),
        ReservationType.RAIL_KORAIL: KorailReservationAdapter(
            korail_timetable_url, korail_service_key
        ),
        ReservationType.RAIL_SRT: SrtReservationAdapter(),
    }


ADAPTERS = build_adapter_registry()


def get_adapter(reservation_type: ReservationType) -> ReservationAdapter:
    try:
        return ADAPTERS[reservation_type]
    except KeyError as exc:
        raise LookupError(f"No adapter is registered for {reservation_type.value}") from exc


def register_adapter(adapter: ReservationAdapter) -> None:
    """Register/replace a service adapter for application composition and tests."""
    if adapter.reservation_type in ADAPTERS:
        raise ValueError(f"Adapter already registered for {adapter.reservation_type.value}")
    ADAPTERS[adapter.reservation_type] = adapter
