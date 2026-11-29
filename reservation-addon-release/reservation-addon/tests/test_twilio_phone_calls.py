import pytest

from reservation_addon.services.twilio.conversation import advance, initial_state
from reservation_addon.services.twilio.state_machine import (
    ConversationStage,
    classify_availability,
    classify_confirmation,
    extract_alternative_schedule,
    map_twilio_status,
)
from reservation_addon.services.twilio.security import (
    SignatureVerifierUnavailable,
    verify_twilio_signature,
)


def create_approved_call(client, admin_headers, transition_status=True):
    entity = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Test Hotel",
            "phone_number": "02-1234-5678",
            "address_or_region": "Seoul",
            "business_type": "hotel",
            "phone_source": "user provided",
        },
    ).json()
    reservation = client.post(
        "/api/v1/reservations",
        headers=admin_headers,
        json={
            "kind": "general",
            "provider": "Test Hotel",
            "business_type": "hotel",
            "entity_id": entity["id"],
            "hotel_request": {
                "hotel_name": "Test Hotel",
                "phone_number": "02-1234-5678",
                "checkin_date": "2027-01-10",
                "checkout_date": "2027-01-12",
                "guests": 2,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 250000,
            },
        },
    ).json()
    if transition_status:
        transition = client.post(
            f"/api/v1/reservations/{reservation['id']}/transition",
            headers=admin_headers,
            json={"status": "awaiting_admin"},
        )
        assert transition.status_code == 200
        reservation = transition.json()
    plan = client.post(
        "/api/v1/call-plans",
        headers=admin_headers,
        json={
            "entity_id": entity["id"],
            "reservation_id": reservation["id"],
            "reservation_inquiry": "Check room availability",
            "call_script": "Please check this reservation request.",
            "questions": ["Is a room available?"],
            "price_and_condition_limits": "Do not exceed the approved budget.",
            "accept_alternatives": True,
        },
    ).json()
    client.post(
        f"/api/v1/call-plans/{plan['id']}/request-approval",
        headers=admin_headers,
    )
    approved = client.post(
        f"/api/v1/call-plans/{plan['id']}/decision",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"decision": "approved"},
    )
    assert approved.status_code == 200
    return reservation


def start_call(client, reservation, admin_headers, key="phone-call-test-key-0001"):
    return client.post(
        f"/api/v1/admin/reservations/{reservation['id']}/phone-call",
        headers=admin_headers,
        json={"idempotency_key": key},
    )


def test_call_requires_approval_and_mock_submission_is_idempotent(
    client, admin_headers
):
    reservation = create_approved_call(client, admin_headers)
    entity = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Unapproved Hotel",
            "phone_number": "02-9876-5432",
            "address_or_region": "Seoul",
            "business_type": "hotel",
            "phone_source": "user provided",
        },
    ).json()
    unapproved = client.post(
        "/api/v1/reservations",
        headers=admin_headers,
        json={
            "kind": "general",
            "provider": "Unapproved Hotel",
            "business_type": "hotel",
            "entity_id": entity["id"],
            "hotel_request": {
                "hotel_name": "Unapproved Hotel",
                "phone_number": "02-9876-5432",
                "checkin_date": "2027-02-10",
                "checkout_date": "2027-02-12",
                "guests": 1,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 150000,
            },
        },
    ).json()
    transition = client.post(
        f"/api/v1/reservations/{unapproved['id']}/transition",
        headers=admin_headers,
        json={"status": "awaiting_admin"},
    )
    assert transition.status_code == 200
    unapproved = transition.json()
    rejected = start_call(client, unapproved, admin_headers)
    assert rejected.status_code == 409
    assert client.get(
        f"/api/v1/admin/reservations/{unapproved['id']}/phone-call",
        headers=admin_headers,
    ).status_code == 404

    first = start_call(client, reservation, admin_headers)
    assert first.status_code == 200
    record = first.json()
    assert record["status"] == "queued"
    assert record["call_sid"].startswith("CA")
    assert record["external_request_sent"] is False
    revoke = client.post(
        f"/api/v1/call-plans/{record['call_plan_id']}/revoke",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"note": "Attempt already started"},
    )
    assert revoke.status_code == 409
    manual_status = client.post(
        f"/api/v1/call-plans/{record['call_plan_id']}/status",
        headers={**admin_headers, "X-Admin-Actor": "admin"},
        json={"status": "call_completed"},
    )
    assert manual_status.status_code == 409

    same_request = start_call(client, reservation, admin_headers)
    assert same_request.status_code == 200
    assert same_request.json()["id"] == record["id"]
    duplicate_attempt = start_call(
        client, reservation, admin_headers, key="phone-call-test-key-0002"
    )
    assert duplicate_attempt.status_code == 409


def test_call_endpoint_is_admin_only(client, user_headers, admin_headers):
    reservation = create_approved_call(client, admin_headers)
    response = start_call(client, reservation, user_headers)
    assert response.status_code == 403


def test_call_rejects_reservation_changed_after_approval(client, admin_headers):
    reservation = create_approved_call(
        client, admin_headers, transition_status=False
    )
    changed_details = dict(reservation["reservation_details"])
    changed_details["special_requests"] = "Changed after approval"
    updated = client.patch(
        f"/api/v1/reservations/{reservation['id']}",
        headers=admin_headers,
        json={"reservation_details": changed_details},
    )
    assert updated.status_code == 200
    transition = client.post(
        f"/api/v1/reservations/{reservation['id']}/transition",
        headers=admin_headers,
        json={"status": "awaiting_admin"},
    )
    assert transition.status_code == 200
    response = start_call(client, transition.json(), admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "approved reservation or call plan has changed"


@pytest.mark.parametrize(
    ("failure", "failure_code"),
    [
        ("rejected", "provider_rejected_request"),
        ("unavailable", "provider_unavailable"),
    ],
)
def test_mock_provider_failures_are_recorded_without_external_calls(
    client, admin_headers, monkeypatch, failure, failure_code
):
    import reservation_addon.app as app_module

    from reservation_addon.services.twilio.mock_client import MockTwilioClient

    monkeypatch.setattr(
        app_module,
        "build_twilio_client",
        lambda settings: MockTwilioClient(failure=failure),
    )
    reservation = create_approved_call(client, admin_headers)
    response = start_call(client, reservation, admin_headers)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "failed"
    assert result["failure_code"] == failure_code
    assert result["external_request_sent"] is False


def test_signed_webhooks_record_outcome_without_confirming_reservation(
    client, admin_headers, monkeypatch
):
    import reservation_addon.app as app_module

    monkeypatch.setattr(
        app_module,
        "verify_twilio_signature",
        lambda auth_token, url, params, signature: signature == "valid-test-signature",
    )
    reservation = create_approved_call(client, admin_headers)
    call = start_call(client, reservation, admin_headers).json()
    call_id = call["id"]
    call_sid = call["call_sid"]
    signature_headers = {"X-Twilio-Signature": "valid-test-signature"}

    invalid = client.post(
        f"/api/v1/webhooks/twilio/status/{call_id}",
        headers={"X-Twilio-Signature": "invalid"},
        data={"CallSid": call_sid, "CallStatus": "ringing"},
    )
    assert invalid.status_code == 403

    ringing = client.post(
        f"/api/v1/webhooks/twilio/status/{call_id}",
        headers=signature_headers,
        data={"CallSid": call_sid, "CallStatus": "ringing"},
    )
    assert ringing.status_code == 204
    duplicate = client.post(
        f"/api/v1/webhooks/twilio/status/{call_id}",
        headers=signature_headers,
        data={"CallSid": call_sid, "CallStatus": "ringing"},
    )
    assert duplicate.status_code == 204

    first_voice = client.post(
        f"/api/v1/webhooks/twilio/voice/{call_id}",
        headers=signature_headers,
        data={"CallSid": call_sid},
    )
    assert first_voice.status_code == 200
    assert "<Gather" in first_voice.text

    available = client.post(
        f"/api/v1/webhooks/twilio/voice/{call_id}/gather",
        headers=signature_headers,
        data={"CallSid": call_sid, "SpeechResult": "네, 예약 가능합니다"},
    )
    assert available.status_code == 200
    assert "<Gather" in available.text

    confirmed = client.post(
        f"/api/v1/webhooks/twilio/voice/{call_id}/gather",
        headers=signature_headers,
        data={
            "CallSid": call_sid,
            "SpeechResult": "네, 예약 확정되었습니다. 예약번호 ABC123",
        },
    )
    assert confirmed.status_code == 200
    assert "<Hangup" in confirmed.text

    completed = client.post(
        f"/api/v1/webhooks/twilio/status/{call_id}",
        headers=signature_headers,
        data={"CallSid": call_sid, "CallStatus": "completed"},
    )
    assert completed.status_code == 204
    record = client.get(
        f"/api/v1/admin/reservations/{reservation['id']}/phone-call",
        headers=admin_headers,
    ).json()
    assert record["status"] == "completed"
    assert record["availability"] == "available"
    assert record["booking_confirmed"] is True
    assert record["reservation_reference"] == "ABC123"
    assert record["external_request_sent"] is False
    assert "예약 가능합니다" not in str(record)
    current_reservation = client.get(
        f"/api/v1/reservations/{reservation['id']}",
        headers=admin_headers,
    ).json()
    assert current_reservation["status"] == reservation["status"]
    assert current_reservation["phone_approval_status"] == "call_completed"


@pytest.mark.parametrize(
    ("final_status", "expected_status", "requires_review"),
    [
        ("no-answer", "no_answer", True),
        ("busy", "busy", True),
        ("failed", "failed", False),
    ],
)
def test_unsuccessful_provider_outcomes_are_recorded(
    client, admin_headers, monkeypatch, final_status, expected_status, requires_review
):
    import reservation_addon.app as app_module

    monkeypatch.setattr(
        app_module,
        "verify_twilio_signature",
        lambda auth_token, url, params, signature: signature == "valid-test-signature",
    )
    reservation = create_approved_call(client, admin_headers)
    call = start_call(client, reservation, admin_headers).json()
    headers = {"X-Twilio-Signature": "valid-test-signature"}
    for provider_status in ("initiated", "ringing", final_status):
        response = client.post(
            f"/api/v1/webhooks/twilio/status/{call['id']}",
            headers=headers,
            data={"CallSid": call["call_sid"], "CallStatus": provider_status},
        )
        assert response.status_code == 204
    result = client.get(
        f"/api/v1/admin/reservations/{reservation['id']}/phone-call",
        headers=admin_headers,
    ).json()
    assert result["status"] == expected_status
    assert result["requires_review"] is requires_review
    assert result["ended_at"] is not None
    updated = client.get(
        f"/api/v1/reservations/{reservation['id']}",
        headers=admin_headers,
    ).json()
    assert updated["phone_approval_status"] == "call_failed"


def test_conversation_classifier_fails_closed_on_uncertain_answers():
    assert classify_availability("예약 가능하지 않습니다").value == "unavailable"
    assert classify_availability("아마 가능할 것 같습니다").value == "unknown"
    assert classify_confirmation("아니요") is False
    assert classify_confirmation("예약 확정은 아직 아닙니다") is False

    state = advance(initial_state(), "잘 모르겠습니다", accept_alternatives=False)
    assert state["stage"] == ConversationStage.REQUIRES_REVIEW.value
    assert state["requires_review"] is True
    assert state["booking_confirmed"] is None


def test_alternative_and_provider_outcome_scenarios():
    unavailable = advance(initial_state(), "예약이 불가능합니다", accept_alternatives=True)
    assert unavailable["availability"] == "unavailable"
    assert unavailable["stage"] == ConversationStage.ALTERNATIVE.value

    alternative = advance(unavailable, "내일 오후 3시에 가능합니다", accept_alternatives=True)
    assert alternative["alternative_schedule"] == "내일 오후 3시"
    assert alternative["availability"] == "available"
    assert alternative["stage"] == ConversationStage.CONFIRMATION.value

    assert map_twilio_status("no-answer").value == "no_answer"
    assert map_twilio_status("busy").value == "busy"
    assert map_twilio_status("failed").value == "failed"
    assert map_twilio_status("ringing").value == "ringing"


def test_korean_alternative_schedule_is_extracted():
    assert extract_alternative_schedule("내일 오후 3시에 가능합니다") == "내일 오후 3시"


def test_signature_verification_fails_closed_without_a_valid_signature():
    try:
        assert not verify_twilio_signature(
            "test-auth-token",
            "https://webhook.test/callback",
            {"CallStatus": "completed"},
            "invalid-signature",
        )
    except SignatureVerifierUnavailable:
        pass
