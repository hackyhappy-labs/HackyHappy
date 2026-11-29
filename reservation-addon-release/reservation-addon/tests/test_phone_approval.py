from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.orm import Session

from reservation_addon.persistence.models import PhoneCallPlanRow


def create_hotel_reservation(client, admin_headers):
    entity = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Busan Hotel",
            "phone_number": "051-234-5678",
            "address_or_region": "Busan",
            "business_type": "hotel",
            "phone_source": "hotel official website",
        },
    ).json()
    reservation = client.post(
        "/api/v1/reservations",
        headers=admin_headers,
        json={
            "kind": "general",
            "provider": "Busan Hotel",
            "business_type": "hotel",
            "entity_id": entity["id"],
            "hotel_request": {
                "hotel_name": "Busan Hotel",
                "phone_number": "051-234-5678",
                "checkin_date": "2027-01-10",
                "checkout_date": "2027-01-12",
                "guests": 2,
                "rooms": 1,
                "room_type": "Deluxe twin",
                "breakfast": True,
                "budget_ceiling": 250000,
                "special_requests": "Non-smoking room",
            },
        },
    ).json()
    return entity, reservation


def create_call_plan(client, entity, reservation, admin_headers):
    return client.post(
        "/api/v1/call-plans",
        headers=admin_headers,
        json={
            "entity_id": entity["id"],
            "reservation_id": reservation["id"],
            "reservation_inquiry": "Ask availability for two nights",
            "call_script": "Hello, I would like to ask about a room reservation.",
            "questions": ["Is breakfast included?", "What is the cancellation deadline?"],
            "price_and_condition_limits": "Do not exceed KRW 250000 total; free cancellation required.",
            "accept_alternatives": False,
        },
    )


def test_hotel_reservation_stores_structured_request(client, admin_headers, user_headers):
    _, reservation = create_hotel_reservation(client, admin_headers)
    assert reservation["kind"] == "general"
    assert reservation["business_type"] == "hotel"
    assert reservation["hotel_request"]["checkin_date"] == "2027-01-10"
    assert reservation["hotel_request"]["checkout_date"] == "2027-01-12"
    assert reservation["hotel_request"]["guests"] == 2
    assert reservation["phone_approval_status"] == "not_requested"
    assert client.get(
        f"/api/v1/reservations/{reservation['id']}", headers=user_headers
    ).status_code == 404


def test_call_requires_admin_approval_and_records_snapshot(client, user_headers, admin_headers):
    entity, reservation = create_hotel_reservation(client, admin_headers)
    plan_response = create_call_plan(client, entity, reservation, admin_headers)
    assert plan_response.status_code == 200
    plan = plan_response.json()
    assert plan["status"] == "call_plan_ready"
    assert plan["business_name"] == "Busan Hotel"
    assert plan["phone_number"] == "+82512345678"

    requested = client.post(
        f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers
    )
    assert requested.json()["status"] == "awaiting_admin_approval"
    assert client.get(
        f"/api/v1/call-plans/{plan['id']}", headers=user_headers
    ).status_code == 403

    unapproved_calling = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "calling"},
    )
    assert unapproved_calling.status_code == 409

    unauthorized_decision = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**user_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert unauthorized_decision.status_code == 403

    spoofed_identity = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "someone-else"},
        json={"decision": "approved"},
    )
    assert spoofed_identity.status_code == 403

    approved = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved", "note": "Verified reservation details"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    approval = client.get(
        f"/api/v1/call-plans/{plan['id']}/approval", headers=admin_headers
    )
    assert approval.status_code == 200
    assert approval.json()["decided_by"] == "admin"
    assert approval.json()["phone_snapshot"] == "+82512345678"
    assert approval.json()["call_plan_snapshot"]["call_script"].startswith("Hello")
    assert approval.json()["decided_at"]
    assert client.get(
        f"/api/v1/call-plans/{plan['id']}/approval", headers=user_headers
    ).status_code == 403

    # No phone or plan edit route exists; approvals cannot silently outlive changed targets.
    assert client.patch(
        f"/api/v1/businesses/{entity['id']}",
        headers=admin_headers,
        json={"phone_number": "02-0000-0000"},
    ).status_code == 404
    assert client.patch(
        f"/api/v1/call-plans/{plan['id']}",
        headers=admin_headers,
        json={"call_script": "changed script"},
    ).status_code == 405
    unchanged = client.get(
        f"/api/v1/call-plans/{plan['id']}/approval", headers=admin_headers
    ).json()
    assert unchanged["phone_snapshot"] == approval.json()["phone_snapshot"]
    assert unchanged["call_plan_snapshot"] == approval.json()["call_plan_snapshot"]

    duplicate = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert duplicate.status_code == 409

    calling = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "calling"},
    )
    assert calling.status_code == 200
    assert calling.json()["status"] == "calling"
    completed = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "call_completed"},
    )
    assert completed.json()["status"] == "call_completed"


def test_unverified_auto_search_number_cannot_be_approved(client, admin_headers):
    entity = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Candidate Hotel",
            "phone_number": "02-9876-5432",
            "address_or_region": "Seoul",
            "business_type": "hotel",
            "phone_source_type": "auto_search",
            "search_source_url": "https://example.com/contact",
            "searched_at": "2026-12-01T00:00:00Z",
        },
    ).json()
    reservation = client.post(
        "/api/v1/reservations",
        headers=admin_headers,
        json={
            "kind": "general",
            "provider": "Candidate Hotel",
            "business_type": "hotel",
            "entity_id": entity["id"],
            "hotel_request": {
                "hotel_name": "Candidate Hotel",
                "phone_number": "02-9876-5432",
                "checkin_date": "2027-03-10",
                "checkout_date": "2027-03-11",
                "guests": 1,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 100000,
            },
        },
    ).json()
    plan = create_call_plan(client, entity, reservation, admin_headers).json()
    client.post(f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers)
    denied = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert denied.status_code == 409

    client.post(
        f"/api/v1/businesses/{entity['id']}/verify-phone",
        headers=admin_headers,
        json={"verified": True},
    )
    allowed = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert allowed.status_code == 200


def test_approved_call_plan_change_invalidates_calling_transition(client, admin_headers):
    entity, reservation = create_hotel_reservation(client, admin_headers)
    plan = create_call_plan(client, entity, reservation, admin_headers).json()
    client.post(f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers)
    approved = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert approved.status_code == 200

    with Session(client.app.state.engine) as session:
        current = session.get(PhoneCallPlanRow, plan["id"])
        current.call_script = "Changed after approval"
        session.commit()

    response = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "calling"},
    )
    assert response.status_code == 409


def test_concurrent_approval_decisions_are_single_use(client, admin_headers):
    entity, reservation = create_hotel_reservation(client, admin_headers)
    plan = create_call_plan(client, entity, reservation, admin_headers).json()
    client.post(f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers)

    def decide():
        return client.post(
            f"/api/v1/call-plans/{plan['id']}/decision",
            headers={**admin_headers, "X-Admin-Actor": "admin"},
            json={"decision": "approved"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: decide(), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 409]


def test_admin_can_revoke_unused_approval_and_it_cannot_be_reused(client, admin_headers):
    entity, reservation = create_hotel_reservation(client, admin_headers)
    plan = create_call_plan(client, entity, reservation, admin_headers).json()
    client.post(f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers)
    approved = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert approved.status_code == 200
    revoked = client.post(
        f"/api/v1/call-plans/{plan['id']}/revoke",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"note": "Reservation request withdrawn"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    calling = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "calling"},
    )
    assert calling.status_code == 409


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_owner_can_read_approval_result_without_internal_admin_data(
    client, user_headers, admin_headers, decision
):
    entity = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Local Restaurant",
            "phone_number": "02-2345-6789",
            "address_or_region": "Seoul",
            "business_type": "restaurant",
            "phone_source": "official site",
        },
    ).json()
    reservation = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "restaurant",
            "provider": "Local Restaurant",
            "user_request": "Table booking",
            "reservation_details": {"party_size": 2},
        },
    ).json()
    plan = client.post(
        "/api/v1/call-plans",
        headers=admin_headers,
        json={
            "entity_id": entity["id"],
            "reservation_id": reservation["reservation_id"],
            "reservation_inquiry": "Ask for a table for two",
            "call_script": "Please book a table",
            "questions": ["Is the table available?"],
            "price_and_condition_limits": "No extra charge without confirmation",
        },
    ).json()
    assert client.post(
        f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers
    ).status_code == 200
    decided = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": decision, "note": "INTERNAL REVIEW NOTE"},
    )
    assert decided.status_code == 200

    owner_result = client.get(
        f"/api/v1/reservations/{reservation['reservation_id']}/approval-status",
        headers=user_headers,
    )
    assert owner_result.status_code == 200
    assert owner_result.json()["approval_record"]["decision"] == decision
    assert "decided_at" in owner_result.json()["approval_record"]
    assert "decided_by" not in owner_result.json()["approval_record"]
    assert "phone_snapshot" not in owner_result.json()["approval_record"]
    assert "call_plan_snapshot" not in owner_result.json()["approval_record"]
    assert "note" not in owner_result.json()["approval_record"]
    assert client.get(
        f"/api/v1/call-plans/{plan['id']}/approval", headers=user_headers
    ).status_code == 403

    owner_events = client.get(
        f"/api/v1/reservations/{reservation['reservation_id']}/events",
        headers=user_headers,
    ).json()
    decision_event = next(
        event for event in owner_events if event["event_type"] == "admin_approval_decided"
    )
    assert decision_event["payload"] == {"decision": decision}
    assert decision_event["note"] is None
    assert "INTERNAL REVIEW NOTE" not in str(owner_events)
    admin_events = client.get(
        f"/api/v1/reservations/{reservation['reservation_id']}/events",
        headers=admin_headers,
    ).json()
    admin_decision = next(
        event for event in admin_events if event["event_type"] == "admin_approval_decided"
    )
    assert admin_decision["note"] == "INTERNAL REVIEW NOTE"


def test_admin_can_reject_and_rejected_plan_cannot_enter_calling(client, admin_headers):
    entity, reservation = create_hotel_reservation(client, admin_headers)
    plan = create_call_plan(client, entity, reservation, admin_headers).json()
    client.post(f"/api/v1/call-plans/{plan['id']}/request-approval", headers=admin_headers)
    rejected = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "rejected", "note": "Outside the budget"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    calling = client.post(
        f"/api/v1/call-plans/{plan['id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "calling"},
    )
    assert calling.status_code == 409


def test_hotel_booking_dates_must_be_ordered(client, admin_headers):
    response = client.post(
        "/api/v1/reservations",
        headers=admin_headers,
        json={
            "kind": "general",
            "provider": "Bad dates",
            "business_type": "hotel",
            "hotel_request": {
                "hotel_name": "Hotel",
                "phone_number": "02-1234-5678",
                "checkin_date": "2027-01-12",
                "checkout_date": "2027-01-10",
                "guests": 1,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 100000,
            },
        },
    )
    assert response.status_code == 422
