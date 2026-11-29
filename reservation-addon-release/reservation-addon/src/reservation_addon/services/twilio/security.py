from __future__ import annotations

import hashlib
import hmac
from urllib.parse import parse_qsl


class SignatureVerifierUnavailable(RuntimeError):
    pass


def parse_twilio_form(body: bytes, max_bytes: int = 16_384) -> dict[str, str]:
    if len(body) > max_bytes:
        raise ValueError("webhook body exceeds the allowed size")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, strict_parsing=True)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError("webhook body is invalid") from exc
    params: dict[str, str] = {}
    for key, value in pairs:
        if key in params:
            raise ValueError("webhook contains duplicate form fields")
        params[key] = value
    return params


def verify_twilio_signature(
    auth_token: str,
    canonical_url: str,
    params: dict[str, str],
    signature: str | None,
) -> bool:
    if not auth_token or not canonical_url or not signature:
        return False
    try:
        from twilio.request_validator import RequestValidator
    except ImportError as exc:
        raise SignatureVerifierUnavailable(
            "Twilio signature verification support is unavailable"
        ) from exc
    return bool(RequestValidator(auth_token).validate(canonical_url, params, signature))


def callback_event_key(auth_token: str, event_type: str, params: dict[str, str]) -> str:
    canonical = "\n".join(
        f"{key}={value}" for key, value in sorted(params.items()) if key != "X-Twilio-Signature"
    )
    message = f"{event_type}\n{canonical}".encode("utf-8")
    return hmac.new(auth_token.encode("utf-8"), message, hashlib.sha256).hexdigest()
