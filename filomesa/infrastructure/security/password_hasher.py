"""Bounded async offload adapter for the blocking Argon2id password primitive."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordHasherInterface, PasswordServiceInterface
from filomesa.infrastructure.config.bounded_offload import (
    PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS,
    PASSWORD_HASHER_DEFAULT_MAX_WORKERS,
    PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT,
)
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)


class BoundedPasswordHasher(PasswordHasherInterface):
    """Semaphore-bounded async port around a blocking PasswordServiceInterface.

    The Semaphore caps the total number of concurrently executing plus queued
    hash/verify calls (max_workers + queue_limit). When the Semaphore is
    exhausted the caller receives PASSWORD_SERVICE_BUSY immediately rather
    than waiting indefinitely, so unrelated requests on the same event loop
    stay responsive.

    Lifecycle:
        - Call close() during application shutdown. After close() is called,
          new hash_password()/verify_password() calls raise PASSWORD_SERVICE_BUSY.
        - In-flight Argon2id calls are allowed to finish because ThreadPoolExecutor
          waits for running threads; close() does not force-cancel work that
          has already started.
    """

    def __init__(
        self,
        password_service: PasswordServiceInterface,
        max_workers: int = PASSWORD_HASHER_DEFAULT_MAX_WORKERS,
        queue_limit: int = PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT,
        acquire_timeout: float = PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
        call_timeout: float = PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS,
    ) -> None:
        self._password_service = password_service
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="password-hash")
        self._semaphore = asyncio.Semaphore(max_workers + queue_limit)
        self._acquire_timeout = acquire_timeout
        self._call_timeout = call_timeout
        self._closed = False

    async def hash_password(self, password: str) -> str:
        """Hash a password with bounded concurrency, off the event loop."""
        return await self._dispatch(self._password_service.hash_password, password)

    async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password with bounded concurrency, off the event loop."""
        return await self._dispatch(self._password_service.verify_password, plain_password, hashed_password)

    async def _dispatch[*Ts, R](self, func: Callable[[*Ts], R], *args: *Ts) -> R:
        if self._closed:
            raise AppException(AuthErrorCode.PASSWORD_SERVICE_BUSY, "Password service is shutting down")

        acquired = False
        future: asyncio.Future[R] | None = None
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self._acquire_timeout)
            acquired = True
        except TimeoutError as err:
            raise AppException(
                AuthErrorCode.PASSWORD_SERVICE_BUSY,
                "Password service queue is full; please retry later",
            ) from err

        try:
            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(self._executor, func, *args)
            future.add_done_callback(self._release_slot)
            try:
                return await asyncio.wait_for(asyncio.shield(future), timeout=self._call_timeout)
            except TimeoutError as err:
                # The thread continues running until it finishes. The done
                # callback owns the semaphore slot until the underlying future
                # resolves; we do not force-cancel already-started Argon2id work.
                # We still raise to the caller so unrelated requests are not
                # blocked.
                logger.warning("Password hash/verify timed out after %.1fs; caller notified", self._call_timeout)
                raise AppException(
                    AuthErrorCode.PASSWORD_SERVICE_BUSY,
                    "Password service timed out; please retry later",
                ) from err
        except BaseException:
            if acquired and future is None:
                self._semaphore.release()
            raise

    def _release_slot[T](self, future: asyncio.Future[T]) -> None:
        """Release admission only after the underlying executor future finishes."""
        if not future.cancelled():
            future.exception()
        self._semaphore.release()

    def close(self) -> None:
        """Signal shutdown and wait for in-flight threads to finish."""
        self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=True)
