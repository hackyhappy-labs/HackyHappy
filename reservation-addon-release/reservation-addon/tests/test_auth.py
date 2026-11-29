import asyncio
import hashlib
import json

import pytest
from fastapi import HTTPException

from reservation_addon.config import Settings
from reservation_addon.security.auth import authenticate


def test_authentication_is_required_for_reservation_api(client):
    response = client.post("/api/v1/reservations", json={"kind": "general", "provider": "demo"})
    assert response.status_code == 401


def test_identical_user_and_admin_tokens_fail_closed():
    settings = Settings(api_token="same-secret", admin_token="same-secret")
    with pytest.raises(HTTPException) as error:
        asyncio.run(authenticate(settings=settings, authorization="Bearer same-secret"))
    assert error.value.status_code == 503


def test_short_authentication_tokens_fail_closed():
    settings = Settings(api_token="user-short", admin_token="admin-short")
    with pytest.raises(HTTPException) as error:
        asyncio.run(authenticate(settings=settings, authorization="Bearer admin-short"))
    assert error.value.status_code == 503


def test_hashed_user_tokens_resolve_authenticated_subject_without_headers():
    token = "account-a-token-for-authentication-test-000000"
    settings = Settings(
        user_token_hashes={"account-a": hashlib.sha256(token.encode()).hexdigest()},
        admin_token="admin-token-for-authentication-test-0000000",
    )
    principal = asyncio.run(authenticate(settings=settings, authorization=f"Bearer {token}"))
    assert principal.role == "user"
    assert principal.subject == "account-a"


def test_legacy_user_token_remains_a_single_configured_principal():
    settings = Settings(
        api_token="legacy-user-token-for-authentication-test-0000",
        api_user_id="legacy-account",
        admin_token="admin-token-for-authentication-test-0000000",
    )
    principal = asyncio.run(
        authenticate(
            settings=settings,
            authorization="Bearer legacy-user-token-for-authentication-test-0000",
        )
    )
    assert principal.subject == "legacy-account"


def test_user_token_hash_mapping_loads_from_environment(monkeypatch):
    token_hashes = {"environment-user": "a" * 64}
    monkeypatch.setenv("RESERVATION_USER_TOKEN_HASHES", json.dumps(token_hashes))
    settings = Settings(_env_file=None)
    assert settings.user_token_hashes == token_hashes


def test_non_admin_cannot_transition_reservation(client, user_headers):
    created = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {}},
    ).json()
    response = client.post(
        f"/api/v1/reservations/{created['id']}/transition",
        headers=user_headers,
        json={"status": "awaiting_admin"},
    )
    assert response.status_code == 403
