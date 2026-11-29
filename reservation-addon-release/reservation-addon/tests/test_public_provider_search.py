import asyncio
from datetime import date
from urllib.parse import parse_qs

import httpx

from reservation_addon.domain.models import ReservationType
from reservation_addon.providers.adapters import (
    HotelAdapter,
    IntegrationState,
    KorailReservationAdapter,
    build_adapter_registry,
)
from reservation_addon.providers.directories import (
    HiraHospitalDirectoryProvider,
    NaverLocalSearchProvider,
)
from reservation_addon.providers.rail import KorailRunPlanProvider, TimetableQuery


def test_naver_local_search_maps_public_results_and_limits_requested_fields():
    observed = {}

    def handler(request):
        observed["query"] = parse_qs(request.url.query.decode())
        observed["client_id"] = request.headers["X-Naver-Client-Id"]
        observed["client_secret"] = request.headers["X-Naver-Client-Secret"]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "title": "<b>Sample</b> Hotel",
                        "category": "숙박&gt;호텔",
                        "description": "<b>Near station</b>",
                        "address": "Seoul",
                        "roadAddress": "Seoul Road",
                        "link": "https://example.test/place",
                        "telephone": "",
                    }
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = NaverLocalSearchProvider("local-id", "local-secret", client)
            return await provider.search("Sample Hotel", display=50)

    results = asyncio.run(run())
    assert results == [
        {
            "name": "Sample Hotel",
            "category": "숙박>호텔",
            "description": "Near station",
            "address": "Seoul",
            "road_address": "Seoul Road",
            "source_url": "https://example.test/place",
        }
    ]
    assert observed["query"] == {"query": ["Sample Hotel"], "display": ["5"]}
    assert observed["client_id"] == "local-id"
    assert observed["client_secret"] == "local-secret"


def test_hira_hospital_directory_parses_official_xml_shape():
    observed = {}

    def handler(request):
        observed["params"] = parse_qs(request.url.query.decode())
        return httpx.Response(
            200,
            headers={"content-type": "application/xml"},
            text=(
                "<response><header><resultCode>00</resultCode></header><body><items>"
                "<item><yadmNm>Sample Clinic</yadmNm><addr>Seoul</addr>"
                "<telno>02-000-0000</telno><hospUrl>https://clinic.example</hospUrl>"
                "<ykiho>public-id</ykiho></item></items></body></response>"
            ),
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = HiraHospitalDirectoryProvider("local-service-key", client)
            return await provider.search("Sample Clinic")

    results = asyncio.run(run())
    assert results == [
        {
            "name": "Sample Clinic",
            "address": "Seoul",
            "telephone": "02-000-0000",
            "homepage": "https://clinic.example",
            "provider_id": "public-id",
        }
    ]
    assert observed["params"]["ServiceKey"] == ["local-service-key"]
    assert observed["params"]["yadmNm"] == ["Sample Clinic"]


def test_korail_openapi_uses_documented_run_plan_filters_without_booking():
    observed = {}

    def handler(request):
        observed["params"] = parse_qs(request.url.query.decode())
        return httpx.Response(
            200,
            json={
                "response": {
                    "body": {
                        "items": {
                            "item": [
                                {
                                    "trainNo": "001",
                                    "dptreStnNm": "Seoul",
                                    "arvlStnNm": "Busan",
                                }
                            ]
                        }
                    }
                }
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = KorailRunPlanProvider(
                "https://apis.example.test/korail/run-plan",
                "local-service-key",
                client,
            )
            return await provider.search(
                TimetableQuery("Seoul", "Busan", date(2027, 6, 2))
            )

    results = asyncio.run(run())
    assert results == [
        {"trainNo": "001", "dptreStnNm": "Seoul", "arvlStnNm": "Busan"}
    ]
    assert observed["params"]["serviceKey"] == ["local-service-key"]
    assert observed["params"]["cond[run_ymd::GTE]"] == ["20270602"]
    assert observed["params"]["cond[run_ymd::LTE]"] == ["20270602"]
    assert observed["params"]["cond[dptre_stn_nm::EQ]"] == ["Seoul"]
    assert observed["params"]["cond[arvl_stn_nm::EQ]"] == ["Busan"]


def test_korail_adapter_marks_run_plan_live_but_inventory_unknown():
    adapter = KorailReservationAdapter(
        "https://apis.example.test/korail/run-plan",
        "local-service-key",
    )

    class Provider:
        async def search(self, query):
            return [{"trainNo": "001"}]

    adapter.timetable = Provider()
    result = asyncio.run(
        adapter.search(
            {
                "origin": "Seoul",
                "destination": "Busan",
                "travel_date": "2099-01-01",
                "departure_time": "09:00",
                "passengers": 2,
                "seat_preference": "window",
            }
        )
    )

    assert result.integration_state == IntegrationState.LIVE
    assert result.live_data is True
    assert result.external_request_sent is True
    assert result.data["live_inventory"] is False
    assert result.data["live_booking"] is False
    assert result.data["filters_not_applied"] == [
        "departure_time",
        "passengers",
        "seat_preference",
        "ktx_only",
    ]


def test_provider_registry_advertises_only_configured_lookup_capabilities():
    registry = build_adapter_registry(
        naver_client_id="local-id",
        naver_client_secret="local-secret",
        hira_service_key="local-hira-key",
        korail_timetable_url="https://apis.example.test/korail/run-plan",
        korail_service_key="local-korail-key",
    )

    assert registry[ReservationType.HOTEL].integration_state == IntegrationState.LIVE
    assert registry[ReservationType.RESTAURANT].capabilities.search is True
    assert registry[ReservationType.HOSPITAL].capabilities.search is True
    assert registry[ReservationType.HOTEL].capabilities.check_availability is False
    assert registry[ReservationType.RAIL_KORAIL].integration_state == IntegrationState.LIVE
    assert registry[ReservationType.RAIL_SRT].integration_state == IntegrationState.MOCK
    assert registry[ReservationType.RAIL_KORAIL].capabilities.submit is False


def test_hotel_lookup_sends_only_business_name_not_reservation_pii():
    adapter = HotelAdapter("local-id", "local-secret")
    queries = []

    class Provider:
        async def search(self, query):
            queries.append(query)
            return []

    adapter.search_provider = Provider()
    result = asyncio.run(
        adapter.search(
            {
                "hotel_name": "Sample Hotel",
                "phone_number": "010-1234-5678",
                "checkin_date": "2099-01-01",
                "checkout_date": "2099-01-02",
                "guests": 2,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 200000,
                "special_requests": "private request",
            }
        )
    )

    assert queries == ["Sample Hotel"]
    assert result.integration_state == IntegrationState.LIVE
    assert result.data["live_availability"] is False
    assert result.data["live_booking"] is False


def test_admin_search_route_uses_configured_adapter_without_booking(client, user_headers, admin_headers):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={
            "reservation_type": "hotel",
            "reservation_details": {
                "hotel_name": "Sample Hotel",
                "phone_number": "010-1234-5678",
                "checkin_date": "2099-01-01",
                "checkout_date": "2099-01-02",
                "guests": 2,
                "rooms": 1,
                "room_type": "Standard",
                "breakfast": False,
                "budget_ceiling": 200000,
                "special_requests": "",
            },
        },
    )
    assert created.status_code == 201

    adapter = HotelAdapter("local-id", "local-secret")
    requested_names = []

    class Provider:
        async def search(self, query):
            requested_names.append(query)
            return [{"name": "Sample Hotel"}]

    adapter.search_provider = Provider()
    client.app.state.adapters[ReservationType.HOTEL] = adapter
    reservation_id = created.json()["reservation_id"]

    assert client.post(
        f"/api/v1/reservations/{reservation_id}/search", headers=user_headers
    ).status_code == 403
    searched = client.post(
        f"/api/v1/reservations/{reservation_id}/search", headers=admin_headers
    )
    assert searched.status_code == 200
    assert requested_names == ["Sample Hotel"]
    assert searched.json()["data"]["live_availability"] is False
    assert searched.json()["data"]["live_booking"] is False

    availability = client.post(
        f"/api/v1/reservations/{reservation_id}/availability", headers=admin_headers
    )
    assert availability.status_code == 200
    assert availability.json()["supported"] is False
    assert availability.json()["external_request_sent"] is False
