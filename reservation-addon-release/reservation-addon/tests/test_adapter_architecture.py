import asyncio

import pytest
from pydantic import ValidationError

from reservation_addon.domain.models import ReservationType
from reservation_addon.providers.adapters import (
    AdapterOperation,
    HospitalAdapter,
    IntegrationState,
    NotConnectedAdapter,
    get_adapter,
    register_adapter,
)


@pytest.mark.parametrize(
    ("kind", "details"),
    [
        (
            ReservationType.HOTEL,
            {
                "hotel_name": " Stay Hotel ", "phone_number": "02-1234-5678",
                "checkin_date": "2027-02-01", "checkout_date": "2027-02-03",
                "guests": 2, "rooms": 1, "room_type": " Standard ", "breakfast": False,
                "budget_ceiling": 200000, "special_requests": "quiet room",
            },
        ),
        (
            ReservationType.RESTAURANT,
            {
                "restaurant_name": "Bistro", "reservation_date": "2027-02-01",
                "reservation_time": "19:00", "party_size": 2,
                "reserver_name": "Guest", "phone_number": "010-1234-5678",
            },
        ),
        (
            ReservationType.HOSPITAL,
            {
                "hospital_name": "Clinic", "appointment_date": "2027-02-01",
                "appointment_time": "09:00", "department": "Dental",
                "reserver_name": "Guest", "phone_number": "010-1234-5678",
            },
        ),
        (
            ReservationType.RAIL_KORAIL,
            {"origin": "Seoul", "destination": "Busan", "travel_date": "2027-02-01"},
        ),
        (
            ReservationType.RAIL_SRT,
            {"origin": "Suseo", "destination": "Busan", "travel_date": "2027-02-01"},
        ),
    ],
)
def test_service_adapters_validate_and_normalize_common_request(kind, details):
    adapter = get_adapter(kind)
    normalized = adapter.normalize(details)
    assert normalized
    assert adapter.validate(details) == normalized


def test_hotel_validation_rejects_invalid_phone_and_dates():
    details = {
        "hotel_name": "Hotel", "phone_number": "not a phone",
        "checkin_date": "2027-02-02", "checkout_date": "2027-02-01",
        "guests": 1, "rooms": 1, "room_type": "Standard", "breakfast": False,
        "budget_ceiling": 100000,
    }
    with pytest.raises(ValidationError):
        get_adapter(ReservationType.HOTEL).validate(details)


def test_restaurant_and_hospital_require_contact_and_structured_fields():
    for adapter, details in (
        (get_adapter(ReservationType.RESTAURANT), {"restaurant_name": "Bistro"}),
        (HospitalAdapter(), {"department": "Dental"}),
    ):
        with pytest.raises(ValidationError):
            adapter.validate(details)


@pytest.mark.parametrize(
    ("service", "details"),
    [
        ("restaurant", {
            "restaurant_name": "Namu", "reservation_date": "2000-01-01",
            "reservation_time": "19:00", "party_size": 2, "reserver_name": "Kim",
            "phone_number": "010-1234-5678",
        }),
        ("hospital", {
            "hospital_name": "Clinic", "appointment_date": "2000-01-01",
            "appointment_time": "09:00", "department": "Dental", "reserver_name": "Kim",
            "phone_number": "010-1234-5678",
        }),
    ],
)
def test_past_restaurant_and_hospital_dates_are_rejected(service, details):
    with pytest.raises(ValidationError):
        get_adapter(ReservationType(service)).validate(details)


def test_unsupported_operations_are_explicit_and_do_not_submit():
    adapter = get_adapter(ReservationType.HOTEL)

    async def exercise():
        availability = await adapter.check_availability({})
        submission = await adapter.submit({})
        status = await adapter.get_status("external-ref")
        change = await adapter.change("external-ref", {})
        cancel = await adapter.cancel("external-ref")
        return availability, submission, status, change, cancel

    results = asyncio.run(exercise())
    assert [item.operation for item in results] == [
        AdapterOperation.CHECK_AVAILABILITY,
        AdapterOperation.SUBMIT,
        AdapterOperation.GET_STATUS,
        AdapterOperation.CHANGE,
        AdapterOperation.CANCEL,
    ]
    assert all(item.supported is False for item in results)
    assert all(item.external_request_sent is False for item in results)


def test_result_claim_never_marks_reservation_confirmed_or_trusts_reference():
    async def process():
        return await get_adapter(ReservationType.HOTEL).process_result(
            {"status": "confirmed", "reservation_number": "claimed-123"}
        )

    result = asyncio.run(process())
    assert result.data["confirmation_evidence_required"] is True
    assert result.data["reservation_status_changed"] is False
    assert result.data["reservation_number"] is None
    assert result.data["evidence"] is None


def test_registry_lookup_and_duplicate_registration_behavior():
    assert get_adapter(ReservationType.HOSPITAL).reservation_type == ReservationType.HOSPITAL
    with pytest.raises(ValueError, match="already registered"):
        register_adapter(NotConnectedAdapter(ReservationType.HOSPITAL))
    with pytest.raises(LookupError):
        get_adapter(ReservationType.OTHER)


def test_capabilities_api_reflects_mock_and_manual_support(client, user_headers):
    hotel = client.get(
        "/api/v1/reservation-types/hotel/capabilities", headers=user_headers
    ).json()
    rail = client.get(
        "/api/v1/reservation-types/rail_srt/capabilities", headers=user_headers
    ).json()
    assert hotel["capabilities"]["submit"] is False
    assert hotel["operations"] == ["validate", "normalize", "process_result"]
    assert rail["integration_state"] == IntegrationState.MOCK
    assert rail["capabilities"]["search"] is True
    assert rail["capabilities"]["submit"] is False
