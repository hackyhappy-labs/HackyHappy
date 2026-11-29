import hashlib
import json
from typing import Any


_RESERVATION_REQUEST_FIELDS = (
    "id",
    "owner_id",
    "kind",
    "reservation_type",
    "provider",
    "business_type",
    "entity_id",
    "user_request",
    "reservation_details",
    "booking_request",
    "rail_request",
    "details",
)


def reservation_request_fingerprint(reservation: Any) -> str:
    snapshot = {
        field: getattr(reservation, field)
        for field in _RESERVATION_REQUEST_FIELDS
    }
    serialized = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def provider_operation_fingerprint(
    reservation: Any,
    operation: str,
    target_operation_id: str | None,
    change_request: dict[str, Any],
    target_operation_snapshot: dict[str, Any] | None = None,
) -> str:
    snapshot = {
        "reservation_request_fingerprint": reservation_request_fingerprint(reservation),
        "operation": operation,
        "target_operation_id": target_operation_id,
        "change_request": change_request,
        "target_operation_snapshot": target_operation_snapshot,
    }
    serialized = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()
