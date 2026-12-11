"""Regression proof that password hash/verify calls yield to the event loop.

test_hash_and_verify_yield_to_event_loop is the closed contract path for the
event-loop-heartbeat regression on the async password offload boundary.
"""

from __future__ import annotations

import asyncio
import time
from itertools import pairwise
from unittest.mock import patch

import pytest

from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService


@pytest.mark.asyncio
async def test_hash_and_verify_yield_to_event_loop() -> None:
    """PasswordDomainService must not block the event loop during hash/verify.

    Regression for the confirmed production defect where AuthenticateUserUseCase
    called blocking Argon2id directly on the async request path. A concurrent
    heartbeat coroutine proves the loop keeps making progress on its own clock
    while create_secure_password_hash/authenticate_password run.
    """
    password_hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)
    service = PasswordDomainService(PasswordSecurityService(), password_hasher)

    heartbeat_ticks: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        while not stop.is_set():
            heartbeat_ticks.append(time.monotonic())
            await asyncio.sleep(0.01)  # lint: allow-real-sleep - heartbeat cadence on the real event loop clock

    try:
        heartbeat_task = asyncio.create_task(heartbeat())
        await asyncio.sleep(0.05)  # lint: allow-real-sleep - let real heartbeat ticks land before hashing starts

        hashed = await service.create_secure_password_hash("StrongPass123!")
        assert await service.authenticate_password("StrongPass123!", hashed) is True

        await asyncio.sleep(0.05)  # lint: allow-real-sleep - let real heartbeat ticks land after hashing finishes
        stop.set()
        await heartbeat_task
    finally:
        password_hasher.close()

    # Argon2id's configured cost takes tens of milliseconds; if it ran on
    # the loop, heartbeat ticks would show a gap spanning that duration.
    assert len(heartbeat_ticks) >= 4
    gaps = [b - a for a, b in pairwise(heartbeat_ticks)]
    assert max(gaps) < 0.05


@pytest.mark.asyncio
async def test_domain_service_never_calls_blocking_primitive_directly() -> None:
    """Structural guard: PasswordDomainService must route hash/verify only through
    the async PasswordHasherInterface port, never the sync PasswordServiceInterface
    it was constructed with directly (only is_strong_password, which is pure and
    non-blocking, may be called on that object).
    """

    class RecordingPasswordHasher:
        def __init__(self) -> None:
            self.hash_calls = 0
            self.verify_calls = 0

        async def hash_password(self, password: str) -> str:
            self.hash_calls += 1
            return f"hashed_{password}"

        async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
            self.verify_calls += 1
            return hashed_password == f"hashed_{plain_password}"

    password_hasher = RecordingPasswordHasher()
    sync_password_service = PasswordSecurityService()
    service = PasswordDomainService(sync_password_service, password_hasher)

    with (
        patch.object(PasswordSecurityService, "hash_password") as blocking_hash,
        patch.object(PasswordSecurityService, "verify_password") as blocking_verify,
    ):
        hashed = await service.create_secure_password_hash("StrongPass123!")
        await service.authenticate_password("StrongPass123!", hashed)

        blocking_hash.assert_not_called()
        blocking_verify.assert_not_called()

    assert password_hasher.hash_calls == 1
    assert password_hasher.verify_calls == 1
