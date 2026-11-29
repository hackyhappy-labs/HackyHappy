import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi import HTTPException

from reservation_addon.security.evidence import verify_and_store_evidence

def test_create_is_draft_and_idempotent(client, user_headers):
    payload = {"kind": "rail", "provider": "korail", "details": {"origin": "서울"}, "idempotency_key": "same-1"}
    first = client.post("/api/v1/reservations", headers=user_headers, json=payload)
    second = client.post("/api/v1/reservations", headers=user_headers, json=payload)
    assert first.status_code == 201
    assert first.json()["status"] == "draft"
    assert second.json()["id"] == first.json()["id"]


def test_idempotency_key_cannot_replay_a_different_reservation(client, user_headers):
    first = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {"patient": "A"}, "idempotency_key": "reused"},
    )
    second = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {"patient": "B"}, "idempotency_key": "reused"},
    )
    assert first.status_code == 201
    assert second.status_code == 409


def test_confirmation_requires_evidence(client, user_headers, admin_headers):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "rail", "provider": "srt", "details": {}},
    ).json()
    transition = client.post(
        f"/api/v1/reservations/{record['id']}/transition",
        headers=admin_headers,
        json={"status": "confirmed"},
    )
    assert transition.status_code == 409
    assert client.get(f"/api/v1/reservations/{record['id']}", headers=user_headers).json()["status"] == "draft"


def test_valid_evidence_confirms_only_after_submission(client, user_headers, admin_headers, tmp_path):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        result = client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
        assert result.status_code == 200
    evidence_bytes = b"verified provider confirmation: booking-123"
    evidence_hash = hashlib.sha256(evidence_bytes).hexdigest()
    confirmed = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=official-provider&reference=booking-123&sha256={evidence_hash}",
        headers={**admin_headers, "Content-Type": "application/octet-stream"},
        content=evidence_bytes,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["confirmation_evidence"]["reference"] == "booking-123"
    assert confirmed.json()["confirmation_evidence"]["evidence_hash"] == evidence_hash
    artifact_key = confirmed.json()["confirmation_evidence"]["artifact_key"]
    artifact = tmp_path / "evidence" / artifact_key
    assert artifact.read_bytes() == evidence_bytes
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == evidence_hash
    owner_events = client.get(
        f"/api/v1/reservations/{record['id']}/events", headers=user_headers
    ).json()
    evidence_event = next(
        event for event in owner_events if event["event_type"] == "confirmation_evidence_added"
    )
    assert evidence_event["payload"] == {
        "from": "pending_confirmation",
        "to": "confirmed",
    }


def test_missing_evidence_file_does_not_confirm(client, user_headers, admin_headers):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    response = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=official&reference=R-1&sha256={'0' * 64}",
        headers={**admin_headers, "Content-Type": "application/octet-stream"},
        content=b"",
    )
    assert response.status_code == 400
    current = client.get(f"/api/v1/reservations/{record['id']}", headers=user_headers).json()
    assert current["status"] == "pending_confirmation"
    assert current["confirmation_evidence"] is None


def test_mismatched_file_hash_does_not_confirm_or_store(client, user_headers, admin_headers, tmp_path):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "restaurant", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    response = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=official&reference=R-2&sha256={'0' * 64}",
        headers={**admin_headers, "Content-Type": "application/octet-stream"},
        content=b"different file contents",
    )
    assert response.status_code == 422
    current = client.get(f"/api/v1/reservations/{record['id']}", headers=user_headers).json()
    assert current["status"] == "pending_confirmation"
    assert current["confirmation_evidence"] is None
    assert not list((tmp_path / "evidence").rglob("*.evidence"))


def test_non_admin_cannot_submit_confirmation_evidence(client, user_headers, admin_headers):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "rail", "provider": "korail", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    data = b"ticket evidence"
    digest = hashlib.sha256(data).hexdigest()
    response = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=official&reference=R-3&sha256={digest}",
        headers=user_headers,
        content=data,
    )
    assert response.status_code == 403


def test_hash_only_legacy_payload_cannot_confirm(client, user_headers, admin_headers):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    response = client.post(
        f"/api/v1/reservations/{record['id']}/evidence",
        headers=admin_headers,
        json={
            "source": "official-provider",
            "reference": "booking-legacy",
            "evidence_hash": "a" * 64,
            "verified_at": "2026-11-28T00:00:00Z",
        },
    )
    assert response.status_code == 422
    current = client.get(f"/api/v1/reservations/{record['id']}", headers=user_headers).json()
    assert current["status"] == "pending_confirmation"


def test_cancellation_completion_requires_and_records_separate_evidence(
    client, user_headers, admin_headers
):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        assert client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        ).status_code == 200
    confirmation = b"booking confirmed"
    confirmation_hash = hashlib.sha256(confirmation).hexdigest()
    assert client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=provider&reference=C-1&sha256={confirmation_hash}",
        headers=admin_headers,
        content=confirmation,
    ).status_code == 200
    assert client.post(
        f"/api/v1/reservations/{record['id']}/transition",
        headers=admin_headers,
        json={"status": "cancel_requested"},
    ).status_code == 200
    cancellation = b"provider cancellation confirmation"
    cancellation_hash = hashlib.sha256(cancellation).hexdigest()
    completed = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=provider&reference=X-1&sha256={cancellation_hash}",
        headers=admin_headers,
        content=cancellation,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "cancelled"
    assert completed.json()["cancellation_evidence"]["evidence_hash"] == cancellation_hash
    assert completed.json()["confirmation_evidence"]["evidence_hash"] == confirmation_hash


def test_cancelled_state_cannot_be_set_without_cancellation_evidence(
    client, user_headers, admin_headers
):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    body = b"confirmed"
    digest = hashlib.sha256(body).hexdigest()
    client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=p&reference=r&sha256={digest}",
        headers=admin_headers,
        content=body,
    )
    client.post(
        f"/api/v1/reservations/{record['id']}/transition",
        headers=admin_headers,
        json={"status": "cancel_requested"},
    )
    rejected = client.post(
        f"/api/v1/reservations/{record['id']}/transition",
        headers=admin_headers,
        json={"status": "cancelled"},
    )
    assert rejected.status_code == 409


def test_concurrent_identical_state_transitions_do_not_overwrite(client, user_headers, admin_headers):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {}},
    ).json()

    def transition():
        return client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": "awaiting_admin"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: transition(), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 409]


def test_evidence_storage_rejects_reservation_directory_symlink(
    client, user_headers, admin_headers, tmp_path
):
    record = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "pending_confirmation"):
        client.post(
            f"/api/v1/reservations/{record['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (evidence_root / record["id"]).symlink_to(outside, target_is_directory=True)
    content = b"evidence"
    digest = hashlib.sha256(content).hexdigest()
    response = client.post(
        f"/api/v1/reservations/{record['id']}/evidence?source=provider&reference=R&sha256={digest}",
        headers=admin_headers,
        content=content,
    )
    assert response.status_code == 500
    assert list(outside.iterdir()) == []
    assert client.get(
        f"/api/v1/reservations/{record['id']}/status", headers=admin_headers
    ).json()["reservation_status"] == "pending_confirmation"


def test_evidence_upload_enforces_configured_size_limit(tmp_path):
    async def chunks():
        yield b"four"

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            verify_and_store_evidence(
                chunks(), hashlib.sha256(b"four").hexdigest(), tmp_path / "evidence", uuid4(), 3
            )
        )
    assert error.value.status_code == 413
    assert not (tmp_path / "evidence").exists()


def test_unknown_state_can_recover_but_failed_state_is_terminal(
    client, user_headers, admin_headers
):
    recoverable = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "hotel", "details": {}},
    ).json()
    for status in ("awaiting_admin", "submitted", "unknown", "pending_confirmation"):
        response = client.post(
            f"/api/v1/reservations/{recoverable['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        )
        assert response.status_code == 200

    failed = client.post(
        "/api/v1/reservations",
        headers=user_headers,
        json={"kind": "general", "provider": "clinic", "details": {}},
    ).json()
    for status in ("awaiting_admin", "failed"):
        assert client.post(
            f"/api/v1/reservations/{failed['id']}/transition",
            headers=admin_headers,
            json={"status": status},
        ).status_code == 200
    terminal = client.post(
        f"/api/v1/reservations/{failed['id']}/transition",
        headers=admin_headers,
        json={"status": "awaiting_admin"},
    )
    assert terminal.status_code == 409
