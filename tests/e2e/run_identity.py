"""Run identity generation for repository-owned E2E artifacts."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime


def build_e2e_run_id(*, now: datetime | None = None, nonce: bytes | None = None) -> str:
    """Return a local-timezone timestamp followed by a short collision suffix."""
    timestamp = (now or datetime.now()).astimezone().strftime("%Y-%m-%dT%H-%M-%S")
    entropy = nonce if nonce is not None else uuid.uuid4().bytes
    suffix = hashlib.sha256(entropy).hexdigest()[:8]
    return f"{timestamp}.{suffix}"


__all__ = ["build_e2e_run_id"]
