from datetime import datetime, timezone


def test_admin_can_create_manual_business_and_phone_is_normalized(client, admin_headers):
    response = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "서울 호텔",
            "phone_number": "02-1234-5678",
            "address_or_region": "서울 중구",
            "business_type": "hotel",
            "phone_source": "호텔 공식 홈페이지",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["phone_number"] == "+82212345678"
    assert body["phone_source_type"] == "manual"
    assert body["admin_verified"] is True


def test_business_phone_management_is_admin_only(client, user_headers):
    response = client.post(
        "/api/v1/businesses",
        headers=user_headers,
        json={
            "name": "Clinic",
            "phone_number": "02-1234-5678",
            "address_or_region": "Seoul",
            "business_type": "hospital",
            "phone_source": "official website",
        },
    )
    assert response.status_code == 403
    assert client.get("/api/v1/businesses", headers=user_headers).status_code == 403


def test_invalid_phone_number_is_rejected(client, admin_headers):
    response = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Invalid",
            "phone_number": "call-me-please",
            "address_or_region": "Seoul",
            "business_type": "restaurant",
            "phone_source": "manual note",
        },
    )
    assert response.status_code == 422


def test_auto_search_record_is_not_implicitly_verified_or_searched(client, admin_headers):
    response = client.post(
        "/api/v1/businesses",
        headers=admin_headers,
        json={
            "name": "Hotel Candidate",
            "phone_number": "+82 2 1234 5678",
            "address_or_region": "Seoul",
            "business_type": "hotel",
            "phone_source_type": "auto_search",
            "search_source_url": "https://example.com/hotel/contact",
            "searched_at": datetime.now(timezone.utc).isoformat(),
            "admin_verified": True,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["phone_source_type"] == "auto_search"
    assert body["admin_verified"] is False
    assert body["search_source_url"].startswith("https://")
    assert "search_automated" not in body

    verified = client.post(
        f"/api/v1/businesses/{body['id']}/verify-phone",
        headers=admin_headers,
        json={"verified": True, "note": "Checked against official page"},
    )
    assert verified.status_code == 200
    assert verified.json()["admin_verified"] is True
