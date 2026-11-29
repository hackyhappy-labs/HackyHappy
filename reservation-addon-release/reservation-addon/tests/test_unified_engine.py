import asyncio
import hashlib
from datetime import date, time, timedelta

import pytest

from reservation_addon.domain.models import ReservationType
from reservation_addon.providers.adapters import (
    AdapterOperation,
    HotelAdapter,
    HospitalAdapter,
    IntegrationState,
    KorailReservationAdapter,
    RestaurantAdapter,
    SrtReservationAdapter,
    get_adapter,
)
from reservation_addon.providers.rail import MockTimetableProvider, RailProvider, TimetableQuery
from sqlalchemy.orm import Session

from reservation_addon.persistence.models import ReservationRow


def test_all_reservation_types_implement_common_adapter_contract():
    samples = {
        ReservationType.HOTEL: {"hotel_name": "Mock Hotel"},
        ReservationType.RESTAURANT: {"restaurant_name": "Mock Restaurant"},
        ReservationType.HOSPITAL: {"department": "Dental"},
        ReservationType.RAIL_KORAIL: {
            "origin": "Seoul", "destination": "Busan", "travel_date": "2027-01-01",
            "departure_time": "08:30:00", "passengers": 2, "seat_preference": "window",
        },
        ReservationType.RAIL_SRT: {
            "origin": "Suseo", "destination": "Busan", "travel_date": "2027-01-01",
            "departure_time": "09:00:00", "passengers": 1, "seat_preference": "aisle",
        },
    }

    async def exercise_all():
        results = {}
        for reservation_type, details in samples.items():
            adapter = get_adapter(reservation_type)
            results[reservation_type] = (
                await adapter.search(details),
                await adapter.prepare_request(details),
                await adapter.process_result({"status": "confirmed", "reference": "mock-ref"}),
            )
        return results

    results = asyncio.run(exercise_all())
    assert set(results) == set(samples)
    for reservation_type, (search, prepared, processed) in results.items():
        assert search.reservation_type == reservation_type
        assert search.operation == AdapterOperation.SEARCH
        assert search.external_request_sent is False
        assert prepared.operation == AdapterOperation.PREPARE_REQUEST
        assert prepared.external_request_sent is False
        assert processed.operation == AdapterOperation.PROCESS_RESULT
        assert processed.data["confirmation_evidence_required"] is True
    for reservation_type in (
        ReservationType.HOTEL,
        ReservationType.RESTAURANT,
        ReservationType.HOSPITAL,
    ):
        assert results[reservation_type][0].integration_state == IntegrationState.NOT_CONNECTED
    assert results[ReservationType.RAIL_KORAIL][0].integration_state == IntegrationState.MOCK
    assert results[ReservationType.RAIL_SRT][0].integration_state == IntegrationState.MOCK
    assert isinstance(get_adapter(ReservationType.HOTEL), HotelAdapter)
    assert isinstance(get_adapter(ReservationType.RESTAURANT), RestaurantAdapter)
    assert isinstance(get_adapter(ReservationType.HOSPITAL), HospitalAdapter)
    assert isinstance(get_adapter(ReservationType.RAIL_KORAIL), KorailReservationAdapter)
    assert isinstance(get_adapter(ReservationType.RAIL_SRT), SrtReservationAdapter)


def test_mock_timetable_keeps_provider_and_requested_rail_conditions():
    async def search():
        return await MockTimetableProvider(RailProvider.SR).search(
            TimetableQuery(
                origin="Suseo",
                destination="Busan",
                travel_date=date(2027, 2, 3),
                departure_time=time(10, 15),
                passengers=3,
            )
        )

    trains = asyncio.run(search())
    assert trains[0].provider == RailProvider.SR
    assert trains[0].source == "mock"
    assert trains[0].departure_at.time() == time(10, 15)
    assert trains[0].passengers == 3


def test_new_common_reservation_fields_and_legacy_aliases_coexist(client, user_headers):
    response = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "rail_srt",
            "user_request": "Find a morning seat to Busan",
            "rail_request": {
                "origin": "Suseo",
                "destination": "Busan",
                "travel_date": "2027-03-08",
                "departure_time": "08:30:00",
                "passengers": 2,
                "seat_preference": "window",
            },
        },
    )
    assert response.status_code == 201
    record = response.json()
    assert record["reservation_id"] == record["id"]
    assert record["reservation_type"] == "rail_srt"
    assert record["kind"] == "rail"
    assert record["provider"] == "srt"
    assert record["reservation_status"] == record["status"] == "draft"
    assert record["approval_status"] == record["phone_approval_status"] == "not_requested"
    assert record["user_request"] == "Find a morning seat to Busan"
    assert record["reservation_details"]["departure_time"] == "08:30:00"
    assert record["rail_request"]["seat_preference"] == "window"
    assert record["confirmation_evidence"] is None


def test_user_reservation_list_is_scoped_and_admin_list_is_filterable(
    client, user_headers, user_b_headers, admin_headers
):
    for reservation_type, provider, rail_request in (
        ("restaurant", "Local Bistro", None),
        (
            "rail_korail",
            "korail",
            {"origin": "Seoul", "destination": "Busan", "travel_date": "2027-04-01"},
        ),
    ):
        payload = {
            "reservation_type": reservation_type,
            "provider": provider,
            "reservation_details": {"party_size": 2} if rail_request is None else rail_request,
        }
        response = client.post("/api/v1/reservations", headers=user_headers, json=payload)
        assert response.status_code == 201

    user_list = client.get("/api/v1/reservations", headers=user_headers)
    assert user_list.status_code == 200
    assert len(user_list.json()) == 2
    assert all("owner_id" not in item for item in user_list.json())
    listed = client.get(
        "/api/v1/reservations?reservation_type=rail_korail", headers=admin_headers
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    reservation_id = listed.json()[0]["reservation_id"]
    status = client.get(
        f"/api/v1/reservations/{reservation_id}/status", headers=admin_headers
    )
    assert status.json()["reservation_type"] == "rail_korail"
    owner_status = client.get(
        f"/api/v1/reservations/{reservation_id}/status", headers=user_headers
    )
    assert owner_status.status_code == 200
    assert owner_status.json()["reservation_status"] == "draft"
    assert "approval_status" not in owner_status.json()
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/status", headers=user_b_headers
    ).status_code == 404
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/approval-status", headers=admin_headers
    ).json()["approval_status"] == "not_requested"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/approval-status", headers=user_headers
    ).json()["approval_status"] == "not_requested"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/evidence", headers=admin_headers
    ).status_code == 404


def test_adapter_routes_report_mock_and_unconnected_without_external_calls(
    client, user_headers, admin_headers
):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "rail_korail",
            "reservation_details": {
                "origin": "Seoul",
                "destination": "Busan",
                "travel_date": "2027-05-01",
                "departure_time": "07:45:00",
                "passengers": 2,
                "seat_preference": "aisle",
            },
        },
    ).json()
    reservation_id = created["reservation_id"]
    assert client.post(
        f"/api/v1/reservations/{reservation_id}/search", headers=user_headers
    ).status_code == 403
    search = client.post(
        f"/api/v1/reservations/{reservation_id}/search", headers=admin_headers
    )
    assert search.status_code == 200
    result = search.json()
    assert result["integration_state"] == "mock"
    assert result["live_data"] is False
    assert result["external_request_sent"] is False
    assert result["data"]["live_inventory"] is False
    assert result["data"]["trains"][0]["provider"] == "korail"
    assert result["data"]["trains"][0]["passengers"] == 2

    prepared = client.post(
        f"/api/v1/reservations/{reservation_id}/prepare-request", headers=admin_headers
    )
    assert prepared.json()["data"]["prepared"] is True
    assert prepared.json()["external_request_sent"] is False
    processed = client.post(
        f"/api/v1/reservations/{reservation_id}/process-result",
        headers=admin_headers,
        json={"result": {"status": "confirmed", "reference": "demo"}},
    )
    assert processed.json()["data"]["confirmation_evidence_required"] is True
    assert client.get(
        "/api/v1/reservation-types/hotel/capabilities", headers=user_headers
    ).json()["integration_state"] == "not_connected"


def test_rail_timetable_api_marks_mock_and_accepts_full_search_conditions(client, user_headers):
    response = client.get(
        "/api/v1/rail/timetable?origin=Seoul&destination=Busan&travel_date=2027-06-02"
        "&provider=srt&departure_time=11:20:00&passengers=4&seat_preference=window",
        headers=user_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "srt"
    assert body["integration_state"] == "mock"
    assert body["live_data"] is False
    assert body["live_booking"] is False
    assert body["trains"][0]["provider"] == "srt"
    assert body["trains"][0]["departure_at"].endswith("11:20:00")
    assert body["trains"][0]["passengers"] == 4


def test_rail_search_rejects_same_station_and_past_date(client, user_headers):
    same_station = client.get(
        "/api/v1/rail/timetable?origin=Seoul&destination=seoul&travel_date=2027-06-02",
        headers=user_headers,
    )
    past = client.get(
        f"/api/v1/rail/timetable?origin=Seoul&destination=Busan&travel_date={(date.today() - timedelta(days=1)).isoformat()}",
        headers=user_headers,
    )
    assert same_station.status_code == 422
    assert past.status_code == 422


@pytest.mark.parametrize("bad_type", ["hotel", "restaurant", "hospital"])
def test_common_reservation_creation_keeps_business_types(client, user_headers, bad_type):
    payload = {"reservation_type": bad_type}
    if bad_type != "hotel":
        payload["reservation_details"] = {"request": "demo"}
    if bad_type == "hotel":
        payload["hotel_request"] = {
            "hotel_name": "Test Hotel",
            "phone_number": "02-1234-5678",
            "checkin_date": "2027-07-01",
            "checkout_date": "2027-07-02",
            "guests": 1,
            "rooms": 1,
            "room_type": "Standard",
            "breakfast": False,
            "budget_ceiling": 100000,
        }
    response = client.post("/api/v1/reservations", headers=user_headers, json=payload)
    assert response.status_code == 201
    assert response.json()["reservation_type"] == bad_type
    assert response.json()["kind"] == "general"


def test_structured_request_cannot_conflict_with_common_details(client, user_headers):
    response = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "rail_srt",
            "rail_request": {
                "origin": "Suseo",
                "destination": "Busan",
                "travel_date": "2027-08-01",
            },
            "reservation_details": {"origin": "Seoul", "destination": "Daegu"},
        },
    )
    assert response.status_code == 422


def test_public_reservation_detail_hides_admin_approval_and_evidence_fields(
    client, user_headers, admin_headers
):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"reservation_type": "restaurant", "provider": "Demo", "user_request": "Table"},
    ).json()
    user_detail = client.get(
        f"/api/v1/reservations/{record['reservation_id']}", headers=user_headers
    )
    admin_detail = client.get(
        f"/api/v1/reservations/{record['reservation_id']}", headers=admin_headers
    )
    assert user_detail.status_code == 200
    assert "approval_status" not in user_detail.json()
    assert "phone_approval_status" not in user_detail.json()
    assert user_detail.json()["confirmation_evidence"] is None
    assert "approval_status" in admin_detail.json()


def test_reservation_ownership_blocks_idor_and_ignores_user_id_headers(
    client, user_headers, user_b_headers, admin_headers
):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "hospital",
            "user_request": "Private appointment details",
            "reservation_details": {"department": "Dental"},
        },
    ).json()
    reservation_id = created["reservation_id"]
    assert created["owner_id"] is None
    with Session(client.app.state.engine) as session:
        row = session.get(ReservationRow, reservation_id)
        assert row.owner_id == "user-a"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/reservations/{reservation_id}",
        headers={**user_b_headers, "X-User-ID": "user-a"},
    ).status_code == 404
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/events", headers=user_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/events",
        headers={**user_b_headers, "X-User-ID": "user-a"},
    ).status_code == 404

    created_by_b = client.post(
        "/api/v1/reservations",
        headers=user_b_headers,
        json={
            "reservation_type": "restaurant",
            "provider": "User B reservation",
            "owner_id": "user-a",
        },
    ).json()
    assert client.get(
        f"/api/v1/reservations/{created_by_b['reservation_id']}", headers=user_b_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/reservations/{created_by_b['reservation_id']}", headers=user_headers
    ).status_code == 404

    # Evidence remains an admin-only API even when the reservation belongs to the caller.
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/evidence", headers=user_headers
    ).status_code == 403
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/evidence", headers=user_b_headers
    ).status_code == 403
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=admin_headers
    ).status_code == 200
    all_rows = client.get("/api/v1/reservations", headers=admin_headers)
    listed_ids = {row["reservation_id"] for row in all_rows.json()}
    assert {reservation_id, created_by_b["reservation_id"]} <= listed_ids


def test_legacy_reservation_without_owner_is_admin_only(client, user_headers, admin_headers):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"reservation_type": "restaurant", "provider": "Legacy row"},
    ).json()
    with Session(client.app.state.engine) as session:
        row = session.get(ReservationRow, created["id"])
        row.owner_id = None
        session.commit()

    assert client.get(
        f"/api/v1/reservations/{created['id']}", headers=user_headers
    ).status_code == 404
    admin_read = client.get(
        f"/api/v1/reservations/{created['id']}", headers=admin_headers
    )
    assert admin_read.status_code == 200
    assert admin_read.json()["owner_id"] is None


def test_admin_created_reservation_is_owned_by_authenticated_admin(
    client, user_headers, admin_headers
):
    created = client.post(
        "/api/v1/reservations",
        headers={**admin_headers, "X-User-ID": "user-a"},
        json={
            "reservation_type": "restaurant",
            "provider": "Admin-created reservation",
            "owner_id": "user-a",
        },
    )
    assert created.status_code == 201
    reservation_id = created.json()["reservation_id"]
    assert created.json()["owner_id"] == "admin"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).status_code == 404


def test_owner_can_edit_draft_without_changing_owner(client, user_headers, user_b_headers):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "restaurant",
            "provider": "Cafe",
            "user_request": "Table for two",
            "reservation_details": {"party_size": 2},
        },
    ).json()
    reservation_id = created["reservation_id"]

    denied = client.patch(
        f"/api/v1/reservations/{reservation_id}",
        headers=user_b_headers,
        json={"user_request": "steal", "owner_id": "user-b"},
    )
    assert denied.status_code == 404
    updated = client.patch(
        f"/api/v1/reservations/{reservation_id}",
        headers=user_headers,
        json={"user_request": "Window seat for two", "owner_id": "user-b"},
    )
    assert updated.status_code == 200
    assert updated.json()["user_request"] == "Window seat for two"
    assert "owner_id" not in updated.json()
    with Session(client.app.state.engine) as session:
        row = session.get(ReservationRow, reservation_id)
        assert row.owner_id == "user-a"
    history = client.get(
        f"/api/v1/reservations/{reservation_id}/events", headers=user_headers
    ).json()
    update_event = next(event for event in history if event["event_type"] == "reservation_updated")
    assert update_event["payload"] == {
        "fields": ["user_request"],
        "changes": {
            "user_request": {
                "from": "Table for two",
                "to": "Window seat for two",
            }
        },
    }
    assert update_event["created_at"]


def test_owner_can_request_cancellation_but_another_user_cannot(
    client, user_headers, user_b_headers, admin_headers
):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"reservation_type": "restaurant", "provider": "Cafe"},
    ).json()
    reservation_id = created["reservation_id"]
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        assert client.post(
            f"/api/v1/reservations/{reservation_id}/transition",
            headers=admin_headers,
            json={"status": status},
        ).status_code == 200
    confirmation = b"restaurant confirmed"
    digest = hashlib.sha256(confirmation).hexdigest()
    assert client.post(
        f"/api/v1/reservations/{reservation_id}/evidence?source=provider&reference=R1&sha256={digest}",
        headers=admin_headers,
        content=confirmation,
    ).status_code == 200

    unauthorized = client.post(
        f"/api/v1/reservations/{reservation_id}/cancel-request",
        headers=user_b_headers,
        json={"note": "not my booking"},
    )
    assert unauthorized.status_code == 404
    cancelled_request = client.post(
        f"/api/v1/reservations/{reservation_id}/cancel-request",
        headers=user_headers,
        json={"note": "Plans changed"},
    )
    assert cancelled_request.status_code == 200
    assert cancelled_request.json()["status"] == "cancel_requested"
    assert "owner_id" not in cancelled_request.json()

    cancellation = b"cancellation processed by administrator"
    cancel_digest = hashlib.sha256(cancellation).hexdigest()
    admin_completion = client.post(
        f"/api/v1/reservations/{reservation_id}/evidence?source=provider&reference=C1&sha256={cancel_digest}",
        headers=admin_headers,
        content=cancellation,
    )
    assert admin_completion.status_code == 200
    assert admin_completion.json()["status"] == "cancelled"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}/status", headers=user_headers
    ).json()["reservation_status"] == "cancelled"
    history = client.get(
        f"/api/v1/reservations/{reservation_id}/events", headers=user_headers
    ).json()
    transitions = [
        event["payload"].get("to")
        for event in history
        if event["event_type"] == "status_changed"
    ]
    assert "cancel_requested" in transitions
    assert all("evidence_hash" not in event["payload"] for event in history)
