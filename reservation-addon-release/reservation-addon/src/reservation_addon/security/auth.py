import hashlib
import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from ..config import Settings, get_settings


@dataclass(frozen=True)
class Principal:
    role: str
    subject: str = "user"


async def authenticate(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    hashes = settings.user_token_hashes
    hashes_are_valid = bool(hashes) and all(
        isinstance(subject, str)
        and subject == subject.strip()
        and 1 <= len(subject.strip()) <= 120
        and subject.strip() != settings.admin_id.strip()
        and isinstance(token_hash, str)
        and len(token_hash) == 64
        and all(character in "0123456789abcdefABCDEF" for character in token_hash)
        for subject, token_hash in hashes.items()
    )
    normalized_hashes = [value.casefold() for value in hashes.values() if isinstance(value, str)]
    normalized_subjects = [subject.strip() for subject in hashes if isinstance(subject, str)]
    hashes_are_unique = len(normalized_hashes) == len(set(normalized_hashes))
    subjects_are_unique = len(normalized_subjects) == len(set(normalized_subjects))
    legacy_is_valid = not settings.api_token or (
        len(settings.api_token) >= 32
        and 1 <= len(settings.api_user_id.strip()) <= 120
        and settings.api_user_id.strip() != settings.admin_id.strip()
        and not hmac.compare_digest(
            hashlib.sha256(settings.api_token.encode("utf-8")).hexdigest(),
            hashlib.sha256(settings.admin_token.encode("utf-8")).hexdigest(),
        )
        and hashlib.sha256(settings.api_token.encode("utf-8")).hexdigest()
        not in normalized_hashes
    )
    if (
        not (settings.api_token or hashes)
        or not legacy_is_valid
        or (hashes and not hashes_are_valid)
        or (hashes and not hashes_are_unique)
        or (hashes and not subjects_are_unique)
        or not settings.admin_token
        or len(settings.admin_token) < 32
        or not settings.admin_id.strip()
        or len(settings.admin_id.strip()) > 120
        or hashlib.sha256(settings.admin_token.encode("utf-8")).hexdigest()
        in normalized_hashes
    ):
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    scheme, separator, candidate = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not candidate:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    if hmac.compare_digest(candidate, settings.admin_token):
        return Principal(role="admin", subject=settings.admin_id.strip())
    if settings.api_token and hmac.compare_digest(candidate, settings.api_token):
        return Principal(role="user", subject=settings.api_user_id.strip())
    candidate_hash = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
    matched_subject = None
    for subject, expected_hash in hashes.items():
        if hmac.compare_digest(candidate_hash, expected_hash.casefold()):
            matched_subject = subject.strip()
    if matched_subject is not None:
        return Principal(role="user", subject=matched_subject)
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token")


async def require_user(principal: Annotated[Principal, Depends(authenticate)]) -> Principal:
    return principal


async def require_assistant_user(
    principal: Annotated[Principal, Depends(require_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    openwebui_user_id: Annotated[str | None, Header(alias="X-OpenWebUI-User-ID")] = None,
) -> Principal:
    """Bind the bearer token subject to the authenticated OpenWebUI user context."""
    if not settings.openwebui_user_subjects:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenWebUI user-to-reservation subject mapping is not configured",
        )
    mapped_subjects = list(settings.openwebui_user_subjects.values())
    if (
        any(not key.strip() or not subject.strip() for key, subject in settings.openwebui_user_subjects.items())
        or len(mapped_subjects) != len(set(mapped_subjects))
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenWebUI user-to-reservation subject mapping is invalid",
        )
    if not openwebui_user_id or len(openwebui_user_id) > 160:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="OpenWebUI user identity is required",
        )
    expected_subject = settings.openwebui_user_subjects.get(openwebui_user_id)
    if expected_subject is None or not hmac.compare_digest(expected_subject, principal.subject):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reservation token does not belong to this OpenWebUI user",
        )
    return principal


async def require_admin(principal: Annotated[Principal, Depends(authenticate)]) -> Principal:
    if principal.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required")
    return principal
