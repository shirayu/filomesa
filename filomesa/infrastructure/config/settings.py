import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor

from filomesa.infrastructure.config.maintenance import (
    CleanupExpiredBrowserCheckUsersJobSettings,
    CleanupExpiredRuntimeRecordsJobSettings,
    CleanupOldSessionsJobSettings,
    MaintenanceSettings,
)
from filomesa.infrastructure.config.models import (
    ApiSettings,
    AuthSettings,
    CorsSettings,
    DatabaseSettings,
    LLMProviderSettings,
    LoggingSettings,
    SecurityHeaderSettings,
    Settings,
)


def run_async[T](coro_factory: Callable[[], Awaitable[T]]) -> T:
    """Run an async factory from synchronous startup integration points."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro_factory())

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(coro_factory()))
        return future.result()


__all__ = [
    "ApiSettings",
    "AuthSettings",
    "CleanupOldSessionsJobSettings",
    "CleanupExpiredBrowserCheckUsersJobSettings",
    "CleanupExpiredRuntimeRecordsJobSettings",
    "CorsSettings",
    "DatabaseSettings",
    "LLMProviderSettings",
    "LoggingSettings",
    "MaintenanceSettings",
    "SecurityHeaderSettings",
    "Settings",
    "run_async",
]
