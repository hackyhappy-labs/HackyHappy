import hashlib
from datetime import date, timedelta

from reservation_addon.domain.models import ReservationType
from reservation_addon.providers.adapters import (
    AdapterCapabilities,
    AdapterOperation,
    AdapterResult,
    IntegrationState,
    NotConnectedAdapter,
)
from reservation_addon.providers.adapters import ADAPTERS


def _create_rail_reservation(client, user_headers, admin_headers):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "rail_korail",
            "user_request": "Travel from Seoul to Busan",
            "rail_request": {
                "origin": "Seoul",
                "destination": "Busan",
                "travel_date": (date.today() + timedelta(days=5)).isoformat(),
                "departure_time": "09:00",
                "passengers": 1,
                "seat_preference": "any",
            },
        },
    )
    assert created.status_code == 201
    reservation_id = created.json()["id"]
    transition = client.post(
        f"/api/v1/reservations/{reservation_id}/transition",
        headers=admin_headers,
        json={"status": "awaiting_admin"},
    )
    assert transition.status_code == 200
    return reservation_id


def _approve_submit(client, reservation_id, admin_headers, key="approval-key-0001"):
    response = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        headers=admin_headers,
        json={
            "operation": "submit",
            "decision": "approved",
            "idempotency_key": key,
        },
    )
    assert response.status_code == 200
    return response.json()["approval_id"]


def _start_operation(client, reservation_id, approval_id, admin_headers, key="operation-key-0001"):
    return client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations",
        headers=admin_headers,
        json={"approval_id": approval_id, "idempotency_key": key},
    )


def test_provider_submit_requires_approval_and_never_treats_mock_as_booking(
    client, user_headers, admin_headers
):
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    approval_id = _approve_submit(client, reservation_id, admin_headers)

    denied = _start_operation(
        client, reservation_id, approval_id, user_headers
    )
    assert denied.status_code == 403

    operation = _start_operation(client, reservation_id, approval_id, admin_headers)
    assert operation.status_code == 200
    result = operation.json()
    assert result["status"] == "not_connected"
    assert result["external_request_sent"] is False
    assert result["reservation_number"] is None

    repeated = _start_operation(client, reservation_id, approval_id, admin_headers)
    assert repeated.status_code == 200
    assert repeated.json()["id"] == result["id"]
    assert len(
        client.get(
            f"/api/v1/admin/reservations/{reservation_id}/provider-operations",
            headers=admin_headers,
        ).json()
    ) == 1
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()["status"] == "awaiting_admin"


def test_provider_approval_rejects_incomplete_reservation_details(
    client, user_headers, admin_headers
):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "restaurant",
            "provider": "local restaurant",
            "reservation_details": {},
        },
    )
    assert created.status_code == 201
    reservation_id = created.json()["id"]
    assert client.post(
        f"/api/v1/reservations/{reservation_id}/transition",
        headers=admin_headers,
        json={"status": "awaiting_admin"},
    ).status_code == 200
    approval = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        headers=admin_headers,
        json={
            "operation": "submit",
            "decision": "approved",
            "idempotency_key": "incomplete-approval-1",
        },
    )
    assert approval.status_code == 409
    assert "approval_id" not in approval.json()


def test_live_adapter_is_called_once_after_approval_but_evidence_is_still_required(
    client, user_headers, admin_headers, monkeypatch
):
    class LocalLiveAdapter(NotConnectedAdapter):
        capabilities = AdapterCapabilities(submit=True)

        def __init__(self):
            super().__init__(ReservationType.RAIL_KORAIL)
            self.integration_state = IntegrationState.LIVE
            self.calls = 0

        async def submit(self, reservation_details, idempotency_key=None):
            self.calls += 1
            return AdapterResult(
                reservation_type=self.reservation_type,
                operation=AdapterOperation.SUBMIT,
                integration_state=IntegrationState.LIVE,
                external_request_sent=True,
                data={
                    "status": "confirmed",
                    "provider_reference": "provider-ref-123",
                    "reservation_number": "booking-123",
                },
            )

    adapter = LocalLiveAdapter()
    monkeypatch.setitem(ADAPTERS, ReservationType.RAIL_KORAIL, adapter)
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    approval_id = _approve_submit(client, reservation_id, admin_headers)

    first = _start_operation(client, reservation_id, approval_id, admin_headers)
    second = _start_operation(client, reservation_id, approval_id, admin_headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["status"] == "pending_confirmation"
    assert first.json()["external_request_sent"] is True
    assert adapter.calls == 1
    reservation = client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()
    assert reservation["status"] == "pending_confirmation"
    assert reservation["confirmation_evidence"] is None


def test_provider_timeout_is_unknown_and_blocks_automatic_retry(
    client, user_headers, admin_headers, monkeypatch
):
    class TimedOutAdapter(NotConnectedAdapter):
        capabilities = AdapterCapabilities(submit=True)

        def __init__(self):
            super().__init__(ReservationType.RAIL_KORAIL)
            self.integration_state = IntegrationState.LIVE

        async def submit(self, reservation_details, idempotency_key=None):
            raise TimeoutError

    monkeypatch.setitem(
        ADAPTERS, ReservationType.RAIL_KORAIL, TimedOutAdapter()
    )
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    approval_id = _approve_submit(client, reservation_id, admin_headers)
    result = _start_operation(
        client, reservation_id, approval_id, admin_headers
    )
    assert result.status_code == 200
    assert result.json()["status"] == "unknown"
    assert result.json()["external_request_sent"] is None
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()["status"] == "unknown"
    assert client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        headers=admin_headers,
        json={
            "operation": "submit",
            "decision": "approved",
            "idempotency_key": "approval-key-0002",
        },
    ).status_code == 409


def test_provider_result_needs_verified_evidence_before_reservation_confirmation(
    client, user_headers, admin_headers
):
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    approval_id = _approve_submit(client, reservation_id, admin_headers)
    operation_id = _start_operation(
        client, reservation_id, approval_id, admin_headers
    ).json()["id"]

    result = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{operation_id}/result",
        headers=admin_headers,
        json={
            "status": "confirmed",
            "provider_reference": "provider-ref-123",
            "reservation_number": "booking-123",
            "summary": "Provider confirmed the request",
        },
    )
    assert result.status_code == 200
    assert result.json()["status"] == "pending_confirmation"
    reservation = client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()
    assert reservation["status"] == "pending_confirmation"
    assert reservation["confirmation_evidence"] is None

    evidence_bytes = b"provider booking evidence"
    evidence_hash = hashlib.sha256(evidence_bytes).hexdigest()
    evidence = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{operation_id}/evidence",
        headers=admin_headers,
        params={
            "source": "provider_document",
            "reference": "booking-123",
            "sha256": evidence_hash,
        },
        content=evidence_bytes,
    )
    assert evidence.status_code == 200
    assert evidence.json()["status"] == "completed"
    assert evidence.json()["evidence"]["evidence_hash"] == evidence_hash
    confirmed = client.get(
        f"/api/v1/reservations/{reservation_id}", headers=admin_headers
    ).json()
    assert confirmed["status"] == "confirmed"
    assert confirmed["confirmation_evidence"]["evidence_hash"] == evidence_hash


def test_provider_retry_requires_new_approval_after_explicit_failure(
    client, user_headers, admin_headers
):
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    first_approval = _approve_submit(client, reservation_id, admin_headers)
    first_operation = _start_operation(
        client, reservation_id, first_approval, admin_headers
    ).json()["id"]
    failed = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{first_operation}/result",
        headers=admin_headers,
        json={"status": "failed", "summary": "Provider rejected the request"},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()["status"] == "failed"

    second_approval = _approve_submit(
        client, reservation_id, admin_headers, key="approval-key-0002"
    )
    second_operation = _start_operation(
        client,
        reservation_id,
        second_approval,
        admin_headers,
        key="operation-key-0002",
    )
    assert second_operation.status_code == 200
    assert second_operation.json()["attempt"] == 2
    assert second_operation.json()["status"] == "not_connected"


def test_provider_cancellation_keeps_booking_evidence_and_requires_cancel_evidence(
    client, user_headers, admin_headers
):
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    submit_approval = _approve_submit(client, reservation_id, admin_headers)
    submit_id = _start_operation(
        client, reservation_id, submit_approval, admin_headers
    ).json()["id"]
    client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{submit_id}/result",
        headers=admin_headers,
        json={
            "status": "confirmed",
            "reservation_number": "booking-123",
        },
    )
    booking_evidence = b"booking proof"
    booking_hash = hashlib.sha256(booking_evidence).hexdigest()
    assert client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{submit_id}/evidence",
        headers=admin_headers,
        params={
            "source": "provider_document",
            "reference": "booking-123",
            "sha256": booking_hash,
        },
        content=booking_evidence,
    ).status_code == 200
    assert client.post(
        f"/api/v1/reservations/{reservation_id}/cancel-request",
        headers=user_headers,
        json={"note": "Please cancel"},
    ).status_code == 200

    approval = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        headers=admin_headers,
        json={
            "operation": "cancel",
            "decision": "approved",
            "idempotency_key": "cancel-approval-key-1",
            "target_operation_id": submit_id,
        },
    )
    assert approval.status_code == 200
    cancel = _start_operation(
        client,
        reservation_id,
        approval.json()["approval_id"],
        admin_headers,
        key="cancel-operation-key-1",
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "not_connected"

    cancel_result = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{cancel.json()['id']}/result",
        headers=admin_headers,
        json={"status": "cancelled"},
    )
    assert cancel_result.status_code == 200
    assert cancel_result.json()["status"] == "pending_confirmation"
    assert client.get(
        f"/api/v1/reservations/{reservation_id}", headers=user_headers
    ).json()["status"] == "cancel_requested"

    cancellation_evidence = b"cancellation proof"
    cancellation_hash = hashlib.sha256(cancellation_evidence).hexdigest()
    complete = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{cancel.json()['id']}/evidence",
        headers=admin_headers,
        params={
            "source": "provider_document",
            "reference": "booking-123",
            "sha256": cancellation_hash,
        },
        content=cancellation_evidence,
    )
    assert complete.status_code == 200
    reservation = client.get(
        f"/api/v1/reservations/{reservation_id}", headers=admin_headers
    ).json()
    assert reservation["status"] == "cancelled"
    assert reservation["confirmation_evidence"]["evidence_hash"] == booking_hash
    assert reservation["cancellation_evidence"]["evidence_hash"] == cancellation_hash


def test_provider_change_is_approved_and_evidenced_without_replacing_booking_proof(
    client, user_headers, admin_headers
):
    reservation_id = _create_rail_reservation(client, user_headers, admin_headers)
    submit_approval = _approve_submit(client, reservation_id, admin_headers)
    submit_id = _start_operation(
        client, reservation_id, submit_approval, admin_headers
    ).json()["id"]
    client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{submit_id}/result",
        headers=admin_headers,
        json={"status": "confirmed", "reservation_number": "booking-123"},
    )
    booking_evidence = b"original booking proof"
    booking_hash = hashlib.sha256(booking_evidence).hexdigest()
    assert client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{submit_id}/evidence",
        headers=admin_headers,
        params={
            "source": "provider_document",
            "reference": "booking-123",
            "sha256": booking_hash,
        },
        content=booking_evidence,
    ).status_code == 200

    approval = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-approvals",
        headers=admin_headers,
        json={
            "operation": "change",
            "decision": "approved",
            "idempotency_key": "change-approval-key-1",
            "target_operation_id": submit_id,
            "change_request": {"departure_time": "10:00"},
        },
    )
    assert approval.status_code == 200
    change = _start_operation(
        client,
        reservation_id,
        approval.json()["approval_id"],
        admin_headers,
        key="change-operation-key-1",
    )
    assert change.status_code == 200
    assert change.json()["status"] == "not_connected"
    result = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{change.json()['id']}/result",
        headers=admin_headers,
        json={"status": "confirmed", "summary": "Change confirmed"},
    )
    assert result.status_code == 200
    changed_evidence = b"updated booking proof"
    changed_hash = hashlib.sha256(changed_evidence).hexdigest()
    evidence = client.post(
        f"/api/v1/admin/reservations/{reservation_id}/provider-operations/{change.json()['id']}/evidence",
        headers=admin_headers,
        params={
            "source": "provider_document",
            "reference": "booking-123",
            "sha256": changed_hash,
        },
        content=changed_evidence,
    )
    assert evidence.status_code == 200
    assert evidence.json()["status"] == "completed"
    reservation = client.get(
        f"/api/v1/reservations/{reservation_id}", headers=admin_headers
    ).json()
    assert reservation["status"] == "confirmed"
    assert reservation["confirmation_evidence"]["evidence_hash"] == booking_hash


def test_search_and_availability_keep_all_five_provider_types_offline(
    client, user_headers, admin_headers
):
    future = (date.today() + timedelta(days=5)).isoformat()
    requests = [
        {
            "reservation_type": "hotel",
            "provider": "local hotel",
            "hotel_request": {
                "hotel_name": "Local Hotel",
                "phone_number": "02-1234-5678",
                "checkin_date": future,
                "checkout_date": (date.today() + timedelta(days=6)).isoformat(),
                "guests": 1,
                "rooms": 1,
                "room_type": "standard",
                "breakfast": False,
                "budget_ceiling": 200000,
            },
        },
        {
            "reservation_type": "restaurant",
            "provider": "local restaurant",
            "reservation_details": {},
        },
        {
            "reservation_type": "hospital",
            "provider": "local hospital",
            "reservation_details": {},
        },
        {
            "reservation_type": "rail_korail",
            "provider": "korail",
            "rail_request": {
                "origin": "Seoul",
                "destination": "Busan",
                "travel_date": future,
                "passengers": 1,
                "seat_preference": "any",
            },
        },
        {
            "reservation_type": "rail_srt",
            "provider": "srt",
            "rail_request": {
                "origin": "Suseo",
                "destination": "Busan",
                "travel_date": future,
                "passengers": 1,
                "seat_preference": "any",
            },
        },
    ]

    for request in requests:
        created = client.post(
            "/api/v1/reservations",
            headers=user_headers,
            json=request,
        )
        assert created.status_code == 201
        reservation_id = created.json()["id"]
        search = client.post(
            f"/api/v1/reservations/{reservation_id}/search",
            headers=admin_headers,
        )
        availability = client.post(
            f"/api/v1/reservations/{reservation_id}/availability",
            headers=admin_headers,
        )
        assert search.status_code == 200
        assert availability.status_code == 200
        assert availability.json()["supported"] is False
        assert availability.json()["external_request_sent"] is False
        if request["reservation_type"].startswith("rail_"):
            assert search.json()["integration_state"] == "mock"
            assert search.json()["data"]["source"] == "mock"
            assert search.json()["live_data"] is False
        else:
            assert search.json()["integration_state"] == "not_connected"
            assert search.json()["supported"] is False
            assert search.json()["external_request_sent"] is False
