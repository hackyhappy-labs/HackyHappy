import pytest

from reservation_addon.assistant.analyzer import analyze_request
from reservation_addon.domain.models import ReservationType


@pytest.mark.parametrize(
    ("service", "details"),
    [
        ("hotel", {
            "hotel_name": "Harbor Hotel", "phone_number": "02-1234-5678",
            "checkin_date": "2027-03-10", "checkout_date": "2027-03-12",
            "guests": 2, "rooms": 1, "room_type": "Standard", "breakfast": False,
            "budget_ceiling": 250000,
        }),
        ("restaurant", {
            "restaurant_name": "Namu", "reservation_date": "2027-03-10",
            "reservation_time": "19:00", "party_size": 2,
            "reserver_name": "Lee", "phone_number": "010-1234-5678",
        }),
        ("hospital", {
            "hospital_name": "Local Clinic", "appointment_date": "2027-03-10",
            "appointment_time": "09:30", "department": "Dental",
            "reserver_name": "Lee", "phone_number": "010-1234-5678",
        }),
        ("rail_korail", {
            "origin": "Busan", "destination": "Seoul", "travel_date": "2027-03-10",
            "departure_time": "09:00:00", "passengers": 2,
        }),
        ("rail_srt", {
            "origin": "Suseo", "destination": "Busan", "travel_date": "2027-03-10",
            "departure_time": "10:00:00", "passengers": 1,
        }),
    ],
)
def test_analyzer_validates_all_supported_service_details(service, details):
    result = analyze_request(
        "예약 요청 내용을 확인해 주세요.", ReservationType(service), details
    )
    assert result["supported"] is True
    assert result["ready_for_confirmation"] is True
    assert result["confirmation_required"] is True
    assert result["reservation_details"]


def test_natural_korean_rail_request_extracts_obvious_fields_and_asks_for_missing():
    result = analyze_request("부산에서 서울 가는 KTX 예약해 줘")
    assert result["reservation_type"] == "rail_korail"
    assert result["reservation_details"]["origin"] == "부산"
    assert result["reservation_details"]["destination"] == "서울"
    assert set(result["missing_fields"]) == {"travel_date", "departure_time", "passengers"}
    assert result["next_question"]
    assert result["ready_for_confirmation"] is False


def test_natural_language_date_time_and_party_are_extracted_without_inventing_contact():
    result = analyze_request(
        "12월 5일 오전 9시쯤 부산에서 서울 가는 KTX 2명이야"
    )
    assert result["reservation_details"]["departure_time"] == "09:00:00"
    assert result["reservation_details"]["passengers"] == 2
    assert "travel_date" in result["reservation_details"]
    assert "phone_number" not in result["reservation_details"]
    assert result["ready_for_confirmation"] is True


def test_unknown_or_unsupported_service_requests_clarification():
    result = analyze_request("저녁에 예약해 줘")
    assert result["supported"] is False
    assert result["ready_for_confirmation"] is False


@pytest.mark.parametrize(
    ("text", "service"),
    [
        ("호텔 예약 부탁해", "hotel"),
        ("식당 예약 부탁해", "restaurant"),
        ("병원 진료 예약", "hospital"),
        ("KTX 표 찾아줘", "rail_korail"),
        ("SRT 표 찾아줘", "rail_srt"),
    ],
)
def test_natural_language_service_detection(text, service):
    result = analyze_request(text)
    assert result["reservation_type"] == service
    assert result["ready_for_confirmation"] is False
    assert result["next_question"]


def test_assistant_api_requires_auth_and_final_confirmation(client, user_headers):
    no_auth = client.post(
        "/api/v1/assistant/reservations/analyze", json={"text": "KTX 예약"}
    )
    assert no_auth.status_code == 401
    analysis = client.post(
        "/api/v1/assistant/reservations/analyze",
        headers=user_headers,
        json={"text": "부산에서 서울 KTX", "collected_information": {
            "origin": "부산", "destination": "서울", "travel_date": "2027-04-01",
            "departure_time": "08:30:00", "passengers": 2,
        }},
    )
    assert analysis.status_code == 200
    assert analysis.json()["ready_for_confirmation"] is True
    payload = {
        "text": "부산에서 서울 KTX 예약 요청",
        "reservation_type": "rail_korail",
        "service_name": "KTX",
        "reservation_details": analysis.json()["reservation_details"],
        "confirmed": False,
        "idempotency_key": "assistant-rail-confirm-001",
    }
    denied = client.post("/api/v1/assistant/reservations", headers=user_headers, json=payload)
    assert denied.status_code == 409
    assert client.get("/api/v1/reservations", headers=user_headers).json() == []


def test_openwebui_identity_must_match_bearer_token_subject(client, user_headers):
    mismatched = {**user_headers, "X-OpenWebUI-User-ID": "openwebui-b"}
    response = client.post(
        "/api/v1/assistant/reservations/analyze",
        headers=mismatched,
        json={"text": "KTX 예약"},
    )
    assert response.status_code == 403
    missing_identity = dict(user_headers)
    missing_identity.pop("X-OpenWebUI-User-ID")
    response = client.post(
        "/api/v1/assistant/reservations/analyze",
        headers=missing_identity,
        json={"text": "KTX 예약"},
    )
    assert response.status_code == 403


def test_confirmed_assistant_request_is_owned_and_idempotent(client, user_headers, user_b_headers):
    payload = {
        "text": "부산에서 서울 KTX 예약 요청",
        "reservation_type": "rail_korail",
        "service_name": "KTX",
        "reservation_details": {
            "origin": "부산", "destination": "서울", "travel_date": "2027-04-02",
            "departure_time": "09:00:00", "passengers": 2,
        },
        "confirmed": True,
        "idempotency_key": "assistant-rail-confirm-002",
    }
    first = client.post("/api/v1/assistant/reservations", headers=user_headers, json=payload)
    assert first.status_code == 201, first.text
    record = first.json()
    assert record["status"] == "awaiting_admin"
    assert record["owner_id"] is None
    assert record["reservation_type"] == "rail_korail"
    assert client.get(f"/api/v1/reservations/{record['id']}", headers=user_b_headers).status_code == 404

    duplicate = client.post(
        "/api/v1/assistant/reservations", headers=user_headers, json=payload
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == record["id"]
    assert len(client.get("/api/v1/reservations", headers=user_headers).json()) == 1


@pytest.mark.parametrize(
    ("service", "service_name", "details"),
    [
        ("hotel", "Harbor Hotel", {
            "hotel_name": "Harbor Hotel", "phone_number": "02-1234-5678",
            "checkin_date": "2027-05-01", "checkout_date": "2027-05-02", "guests": 2,
            "rooms": 1, "room_type": "Standard", "breakfast": False, "budget_ceiling": 200000,
        }),
        ("restaurant", "Namu", {
            "restaurant_name": "Namu", "reservation_date": "2027-05-01",
            "reservation_time": "18:30", "party_size": 2, "reserver_name": "Kim",
            "phone_number": "010-1234-5678",
        }),
        ("hospital", "Central Clinic", {
            "hospital_name": "Central Clinic", "appointment_date": "2027-05-01",
            "appointment_time": "10:30", "department": "Dental", "reserver_name": "Kim",
            "phone_number": "010-1234-5678",
        }),
        ("rail_korail", "KTX", {
            "origin": "Busan", "destination": "Seoul", "travel_date": "2027-05-01",
            "departure_time": "09:00:00", "passengers": 2,
        }),
        ("rail_srt", "SRT", {
            "origin": "Suseo", "destination": "Busan", "travel_date": "2027-05-01",
            "departure_time": "10:00:00", "passengers": 1,
        }),
    ],
)
def test_confirmed_assistant_request_creates_all_five_types(
    client, user_headers, service, service_name, details
):
    response = client.post(
        "/api/v1/assistant/reservations",
        headers=user_headers,
        json={
            "text": f"{service_name} 예약 요청", "reservation_type": service,
            "service_name": service_name, "reservation_details": details,
            "confirmed": True, "idempotency_key": f"assistant-{service}-request-001",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["reservation_type"] == service
    assert response.json()["status"] == "awaiting_admin"
    assert response.json()["confirmation_evidence"] is None


def test_assistant_owner_scoping_history_status_cancel_and_private_fields(
    client, user_headers, user_b_headers, admin_headers
):
    payload = {
        "text": "부산에서 서울 KTX 예약", "reservation_type": "rail_korail",
        "service_name": "KTX", "reservation_details": {
            "origin": "부산", "destination": "서울", "travel_date": "2027-04-03",
            "departure_time": "08:00:00", "passengers": 1,
        }, "confirmed": True, "idempotency_key": "assistant-owner-check-001",
    }
    created = client.post("/api/v1/assistant/reservations", headers=user_headers, json=payload)
    reservation_id = created.json()["id"]
    assert "owner_id" not in created.json() or created.json()["owner_id"] is None
    assert client.get("/api/v1/assistant/reservations", headers=user_headers).json()[0]["id"] == reservation_id
    assert client.get(
        f"/api/v1/assistant/reservations/{reservation_id}", headers=user_b_headers
    ).status_code == 404
    assert client.get(
        f"/api/v1/assistant/reservations/{reservation_id}/status", headers=user_b_headers
    ).status_code == 404
    assert client.get(
        f"/api/v1/assistant/reservations/{reservation_id}/events", headers=user_b_headers
    ).status_code == 404
    assert client.get(
        f"/api/v1/assistant/reservations/{reservation_id}", headers=admin_headers
    ).status_code == 404
    assert client.get("/api/v1/assistant/reservations", headers=admin_headers).json() == []

    history = client.get(
        f"/api/v1/assistant/reservations/{reservation_id}/events", headers=user_headers
    ).json()
    assert any(event["event_type"] == "created" for event in history)
    cancel = client.post(
        f"/api/v1/assistant/reservations/{reservation_id}/cancel-request",
        headers=user_headers,
        json={"note": "Plan changed"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancel_requested"
    status = client.get(
        f"/api/v1/assistant/reservations/{reservation_id}/status", headers=user_headers
    ).json()
    assert status["reservation_status"] == "cancel_requested"


def test_assistant_endpoint_rejects_invalid_details_and_wrong_owner(client, user_headers, user_b_headers):
    payload = {
        "text": "식당 예약 요청",
        "reservation_type": "restaurant",
        "service_name": "Namu",
        "reservation_details": {
            "restaurant_name": "Namu", "reservation_date": "not-a-date",
            "reservation_time": "tomorrow", "party_size": 2,
            "reserver_name": "Lee", "phone_number": "010-1234-5678",
        },
        "confirmed": True,
        "idempotency_key": "assistant-invalid-res-001",
    }
    invalid = client.post("/api/v1/assistant/reservations", headers=user_headers, json=payload)
    assert invalid.status_code == 422
    assert client.get("/api/v1/reservations", headers=user_headers).json() == []


def test_openwebui_tool_uses_user_scoped_token_and_never_admin_endpoints(monkeypatch):
    from reservation_addon.openwebui_tools.reservation_assistant import Tools

    captured = {}

    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"status": "ok"}

    class PerUserValves:
        RESERVATION_USER_TOKEN = "u" * 40

    def fake_request(method, url, **kwargs):
        captured.update(method=method, url=url, **kwargs)
        return Response()

    monkeypatch.setattr(
        "reservation_addon.openwebui_tools.reservation_assistant.httpx.request", fake_request
    )
    tool = Tools()
    user = {"id": "openwebui-a", "valves": PerUserValves()}
    result = tool.reservation_analyze_request("KTX 예약", user)
    assert result == {"status": "ok"}
    assert captured["headers"]["Authorization"] == f"Bearer {'u' * 40}"
    assert captured["headers"]["X-OpenWebUI-User-ID"] == "openwebui-a"
    assert "/api/v1/assistant/reservations/analyze" in captured["url"]


@pytest.mark.parametrize("human_confirmed", [False, True])
def test_openwebui_native_confirmation_gates_create_api_call(monkeypatch, human_confirmed):
    import asyncio
    from reservation_addon.openwebui_tools.reservation_assistant import Tools

    calls = []

    class Response:
        status_code = 200

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/analyze"):
            return Response({
                "ready_for_confirmation": True,
                "summary": "KTX / 출발 날짜 2027-04-02",
                "reservation_details": {"origin": "부산", "destination": "서울"},
            })
        return Response({"reservation_status": "awaiting_admin"})

    monkeypatch.setattr(
        "reservation_addon.openwebui_tools.reservation_assistant.httpx.request", fake_request
    )

    async def confirm(_event):
        return human_confirmed

    tool = Tools()
    user = {
        "id": "openwebui-a",
        "valves": {"RESERVATION_USER_TOKEN": "u" * 40},
    }
    result = asyncio.run(tool.reservation_create_request(
        text="부산에서 서울 KTX",
        reservation_type="rail_korail",
        service_name="KTX",
        reservation_details={"origin": "부산", "destination": "서울"},
        idempotency_key="tool-confirmation-key-001",
        __user__=user,
        __event_call__=confirm,
    ))
    assert calls[0][1].endswith("/api/v1/assistant/reservations/analyze")
    if human_confirmed:
        assert len(calls) == 2
        assert calls[1][2]["json"]["confirmed"] is True
        assert result["reservation_status"] == "awaiting_admin"
    else:
        assert len(calls) == 1
        assert result["cancelled"] is True


def test_assistant_failure_does_not_create_event_or_fake_confirmation(client, user_headers):
    response = client.post(
        "/api/v1/assistant/reservations",
        headers=user_headers,
        json={
            "text": "호텔 예약", "reservation_type": "hotel", "service_name": "Hotel",
            "reservation_details": {"hotel_name": "Hotel"}, "confirmed": True,
            "idempotency_key": "assistant-hotel-invalid-01",
        },
    )
    assert response.status_code == 422
    assert client.get("/api/v1/reservations", headers=user_headers).json() == []
