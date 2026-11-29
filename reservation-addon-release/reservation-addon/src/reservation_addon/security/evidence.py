import hashlib
import hmac
import os
import tempfile
from pathlib import Path
from typing import AsyncIterable
from uuid import UUID

from fastapi import HTTPException, status


async def verify_and_store_evidence(
    chunks: AsyncIterable[bytes],
    expected_sha256: str,
    evidence_dir: str | Path,
    reservation_id: UUID,
    max_bytes: int,
) -> tuple[str, int]:
    """Hash uploaded bytes and persist only when their digest matches the claim."""
    if len(expected_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256):
        raise HTTPException(status_code=422, detail="sha256 must be 64 hexadecimal characters")
    if max_bytes < 1:
        raise HTTPException(status_code=500, detail="Evidence upload limit is misconfigured")

    digest = hashlib.sha256()
    content = bytearray()
    async for chunk in chunks:
        if not chunk:
            continue
        if len(content) + len(chunk) > max_bytes:
            raise HTTPException(status_code=413, detail="Evidence file exceeds the upload limit")
        content.extend(chunk)
        digest.update(chunk)

    if not content:
        raise HTTPException(status_code=400, detail="Evidence file is empty or missing")

    actual_sha256 = digest.hexdigest()
    if not hmac.compare_digest(actual_sha256.lower(), expected_sha256.lower()):
        raise HTTPException(status_code=422, detail="Evidence file SHA-256 does not match")

    root = Path(evidence_dir).resolve()
    target_dir = root / str(reservation_id)
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target_dir.is_symlink() or target_dir.resolve().parent != root:
        raise HTTPException(status_code=500, detail="Evidence storage path is not safe")
    try:
        os.chmod(root, 0o700)
        os.chmod(target_dir, 0o700)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not secure evidence storage permissions",
        ) from exc

    target = target_dir / f"{actual_sha256}.evidence"
    fd, temporary_name = tempfile.mkstemp(prefix=".evidence-", dir=target_dir)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, target)
    except OSError as exc:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not store verified evidence",
        ) from exc

    return f"{reservation_id}/{target.name}", len(content)
