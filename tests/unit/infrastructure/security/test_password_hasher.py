"""Tests for the bounded async password hash/verify offload adapter.

The event-loop-yielding regression proof lives in
tests/unit/domain/services/test_password_async_boundary.py; this file covers
the adapter's own admission/timeout/lifecycle mechanics.
"""

from __future__ import annotations

import asyncio
import threading
from unittest.mock import MagicMock, patch

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService


@pytest.mark.asyncio
async def test_hash_and_verify_round_trip() -> None:
    hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        hashed = await hasher.hash_password("StrongPass123!")
        assert await hasher.verify_password("StrongPass123!", hashed) is True
        assert await hasher.verify_password("wrong", hashed) is False
    finally:
        hasher.close()


@pytest.mark.asyncio
async def test_raises_busy_when_queue_is_saturated() -> None:
    """When max_workers=1 and queue_limit=0 the second concurrent call must fail immediately."""
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_hash(password: str) -> str:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)
        return f"hashed_{password}"

    hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0, acquire_timeout=0.2)

    with patch.object(PasswordSecurityService, "hash_password", staticmethod(blocking_hash)):
        first_task = asyncio.create_task(hasher.hash_password("pw"))
        await asyncio.wait_for(worker_entered.wait(), timeout=5)
        try:
            with pytest.raises(AppException) as exc_info:
                await hasher.hash_password("pw2")
            assert exc_info.value.error_code == AuthErrorCode.PASSWORD_SERVICE_BUSY
        finally:
            block_event.set()
            await first_task
            hasher.close()


@pytest.mark.asyncio
async def test_semaphore_released_after_successful_call() -> None:  # lint: allow-no-assert - second call no BUSY
    """Verify the semaphore slot is released so subsequent calls succeed (no admission leak)."""
    hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)
    try:
        await hasher.hash_password("pw")
        await hasher.hash_password("pw")
    finally:
        hasher.close()


@pytest.mark.asyncio
async def test_raises_busy_after_close() -> None:
    hasher = BoundedPasswordHasher(PasswordSecurityService())
    hasher.close()
    with pytest.raises(AppException) as exc_info:
        await hasher.hash_password("pw")
    assert exc_info.value.error_code == AuthErrorCode.PASSWORD_SERVICE_BUSY


@pytest.mark.asyncio
async def test_raises_busy_when_call_exceeds_timeout() -> None:
    """A hash/verify call that runs longer than call_timeout must raise PASSWORD_SERVICE_BUSY.

    close() does not force-cancel the underlying thread; it is allowed to finish.
    """
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_hash(password: str) -> str:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)
        return f"hashed_{password}"

    hasher = BoundedPasswordHasher(
        PasswordSecurityService(),
        max_workers=1,
        queue_limit=0,
        acquire_timeout=0.05,
        call_timeout=0.05,
    )

    with patch.object(PasswordSecurityService, "hash_password", staticmethod(blocking_hash)):
        try:
            first_task = asyncio.create_task(hasher.hash_password("pw"))
            await asyncio.wait_for(worker_entered.wait(), timeout=5)
            with pytest.raises(AppException) as exc_info:
                await first_task
            assert exc_info.value.error_code == AuthErrorCode.PASSWORD_SERVICE_BUSY

            with pytest.raises(AppException) as second_exc_info:
                await hasher.hash_password("pw2")
            assert second_exc_info.value.message == "Password service queue is full; please retry later"
        finally:
            block_event.set()
            hasher.close()


@pytest.mark.asyncio
async def test_dispatch_releases_semaphore_when_submit_fails_before_future_assignment() -> None:
    """If admission succeeds but executor submission raises before `future` is assigned,

    the semaphore slot must still be released (the `future is None` branch in the
    `except BaseException` handler), otherwise the slot would leak forever.
    """
    hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)

    with patch.object(hasher._executor, "submit", side_effect=RuntimeError("submit failed")):
        with pytest.raises(RuntimeError, match="submit failed"):
            await hasher.hash_password("pw")

    try:
        # If the slot had leaked, this would raise PASSWORD_SERVICE_BUSY instead of succeeding.
        await hasher.hash_password("pw2")
    finally:
        hasher.close()


@pytest.mark.asyncio
async def test_release_slot_skips_exception_fetch_for_cancelled_future() -> None:
    """`_release_slot` must not call `future.exception()` on an already-cancelled future.

    Calling `exception()` on a cancelled asyncio.Future re-raises CancelledError, so the
    guard `if not future.cancelled():` must short-circuit that call.
    """
    hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)
    try:
        await hasher._semaphore.acquire()  # Simulate the slot `_release_slot` is about to free.

        cancelled_future: MagicMock = MagicMock(spec=asyncio.Future)
        cancelled_future.cancelled.return_value = True

        hasher._release_slot(cancelled_future)

        cancelled_future.exception.assert_not_called()
        # The slot was released, so a subsequent call succeeds immediately (queue_limit=0).
        await hasher.hash_password("pw")
    finally:
        hasher.close()


@pytest.mark.asyncio
async def test_cancellation_after_admission_does_not_leak_semaphore_slot() -> None:
    """Cancelling a caller retains the slot until the underlying work finishes.

    This does not force-stop already-started Argon2id work; it only proves the
    bounded queue does not admit replacement work before the cancelled work
    finishes.
    """
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_hash(password: str) -> str:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)
        return f"hashed_{password}"

    hasher = BoundedPasswordHasher(
        PasswordSecurityService(),
        max_workers=1,
        queue_limit=0,
        acquire_timeout=0.05,
        call_timeout=30,
    )

    with patch.object(PasswordSecurityService, "hash_password", staticmethod(blocking_hash)):
        try:
            task = asyncio.create_task(hasher.hash_password("pw"))
            await asyncio.wait_for(worker_entered.wait(), timeout=5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

            with pytest.raises(AppException) as exc_info:
                await asyncio.wait_for(hasher.hash_password("pw2"), timeout=1)
            assert exc_info.value.message == "Password service queue is full; please retry later"

            block_event.set()
            await asyncio.sleep(0.05)  # lint: allow-real-sleep - real wait for the shielded background future to settle

            # A fresh call succeeds only after the cancelled work has finished.
            await asyncio.wait_for(hasher.hash_password("pw3"), timeout=1)
        finally:
            block_event.set()
            await asyncio.sleep(0.05)  # lint: allow-real-sleep - let the shielded background future settle before close
            hasher.close()


@pytest.mark.asyncio
async def test_authenticated_pool_remains_available_while_login_pool_is_saturated() -> None:
    """Anonymous verification load must not consume authenticated-operation slots."""
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_hash(password: str) -> str:
        if password == "anonymous":
            loop.call_soon_threadsafe(worker_entered.set)
            block_event.wait(timeout=10)
        return f"hashed_{password}"

    login_hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)
    authenticated_hasher = BoundedPasswordHasher(PasswordSecurityService(), max_workers=1, queue_limit=0)
    try:
        with patch.object(PasswordSecurityService, "hash_password", staticmethod(blocking_hash)):
            login_task = asyncio.create_task(login_hasher.hash_password("anonymous"))
            await asyncio.wait_for(worker_entered.wait(), timeout=5)
            with pytest.raises(AppException) as exc_info:
                await login_hasher.hash_password("other-anonymous")
            assert exc_info.value.error_code == AuthErrorCode.PASSWORD_SERVICE_BUSY

            assert await authenticated_hasher.hash_password("authenticated") == "hashed_authenticated"
            block_event.set()
            assert await login_task == "hashed_anonymous"
    finally:
        block_event.set()
        login_hasher.close()
        authenticated_hasher.close()
