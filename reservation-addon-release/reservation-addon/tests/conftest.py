import asyncio
import hashlib

import pytest
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from reservation_addon.app import create_app
from reservation_addon.config import Settings
from reservation_addon.db import Base
from reservation_addon.persistence import models  # noqa: F401


@pytest.fixture
def client(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    settings = Settings(
        user_token_hashes={
            "user-a": hashlib.sha256(b"user-a-token-for-local-tests-000000000000").hexdigest(),
            "user-b": hashlib.sha256(b"user-b-token-for-local-tests-000000000000").hexdigest(),
        },
        openwebui_user_subjects={
            "openwebui-a": "user-a",
            "openwebui-b": "user-b",
            "openwebui-admin": "admin",
        },
        admin_token="admin-secret-for-local-tests-000000000000",
        rail_timetable_url="",
        rail_service_key="",
        naver_client_id="",
        naver_client_secret="",
        hira_service_key="",
        twilio_auth_token="twilio-auth-token-for-local-tests-only",
        twilio_webhook_public_base_url="https://webhook.test",
        evidence_dir=str(tmp_path / "evidence"),
    )
    app = create_app(settings=settings, database_url=database_url)

    class SyncASGIClient:
        def _request(self, method, url, **kwargs):
            async def send():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    return await client.request(method, url, **kwargs)

            return asyncio.run(send())

        def get(self, url, **kwargs):
            return self._request("GET", url, **kwargs)

        def post(self, url, **kwargs):
            return self._request("POST", url, **kwargs)

        def patch(self, url, **kwargs):
            return self._request("PATCH", url, **kwargs)

    test_client = SyncASGIClient()
    test_client.app = app
    yield test_client
    app.state.engine.dispose() if hasattr(app.state, "engine") else None
    engine.dispose()


@pytest.fixture
def user_headers():
    return {
        "Authorization": "Bearer user-a-token-for-local-tests-000000000000",
        "X-OpenWebUI-User-ID": "openwebui-a",
    }


@pytest.fixture
def user_b_headers():
    return {
        "Authorization": "Bearer user-b-token-for-local-tests-000000000000",
        "X-OpenWebUI-User-ID": "openwebui-b",
    }


@pytest.fixture
def admin_headers():
    return {
        "Authorization": "Bearer admin-secret-for-local-tests-000000000000",
        "X-OpenWebUI-User-ID": "openwebui-admin",
    }
