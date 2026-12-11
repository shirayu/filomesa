"""Tests for the process-local provider model-list cache."""

import asyncio
import gc

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInvalidatedError
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache


def _model(model_id: str) -> Model:
    return Model(id=model_id, created=123456, object="model", owned_by="test")


def test_rejects_non_positive_ttl() -> None:
    """Cache TTL must be positive so expiration is observable."""
    with pytest.raises(AppException, match="ttl_seconds must be positive"):
        ProviderModelListCache(ttl_seconds=0)


def test_rejects_non_positive_failure_cooldown() -> None:
    """Failure cooldown must be positive so retry suppression is observable."""
    with pytest.raises(AppException, match="failure_cooldown_seconds must be positive"):
        ProviderModelListCache(failure_cooldown_seconds=0)


@pytest.mark.asyncio
async def test_waiter_cancellation_does_not_cancel_shared_producer() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def fetch() -> list[Model]:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return [_model("shared")]

    cache = ProviderModelListCache()
    producer_waiter = asyncio.create_task(cache.get_or_fetch("provider", fetch))
    await asyncio.wait_for(started.wait(), timeout=1.0)
    cancelled_waiter = asyncio.create_task(cache.get_or_fetch("provider", fetch))
    await asyncio.sleep(0)

    cancelled_waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled_waiter

    release.set()
    snapshot = await producer_waiter
    assert snapshot.models == (_model("shared"),)
    assert calls == 1


@pytest.mark.asyncio
async def test_cancelled_only_waiter_retrieves_shared_producer_failure() -> None:
    """A shielded producer must not leak its failure after its only waiter is cancelled."""
    loop = asyncio.get_running_loop()
    captured: list[dict[str, object]] = []
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: captured.append(context))
    started = asyncio.Event()
    release = asyncio.Event()

    async def fetch() -> list[Model]:
        started.set()
        await release.wait()
        raise AppException(ProviderErrorCode.PROVIDER_INACTIVE, "provider failed")

    try:
        cache = ProviderModelListCache()
        waiter = asyncio.create_task(cache.get_or_fetch("provider", fetch))
        await started.wait()
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter

        release.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous_handler)

    assert captured == []


@pytest.mark.asyncio
async def test_invalidation_cancels_old_flight_and_discards_it() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def fetch() -> list[Model]:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return [_model(f"model-{calls}")]

    cache = ProviderModelListCache()
    stale_waiter = asyncio.create_task(cache.get_or_fetch("provider", fetch))
    await asyncio.wait_for(started.wait(), timeout=1.0)
    cache.invalidate("provider")

    with pytest.raises(ProviderModelListCacheInvalidatedError):
        await stale_waiter

    release.set()
    snapshot = await cache.get_or_fetch("provider", fetch)
    assert snapshot.models == (_model("model-2"),)
    assert calls == 2


@pytest.mark.asyncio
async def test_completed_flight_is_rejected_when_invalidation_precedes_waiter_resume() -> None:
    cache = ProviderModelListCache()
    loop = asyncio.get_running_loop()

    async def fetch() -> list[Model]:
        loop.call_soon(cache.invalidate, "provider")
        return [_model("old")]

    with pytest.raises(ProviderModelListCacheInvalidatedError):
        await cache.get_or_fetch("provider", fetch)


@pytest.mark.asyncio
async def test_fetch_result_is_discarded_when_invalidation_occurs_during_fetch() -> None:
    cache = ProviderModelListCache()

    async def fetch() -> list[Model]:
        cache.invalidate("provider")
        return [_model("stale")]

    with pytest.raises(ProviderModelListCacheInvalidatedError):
        await cache.get_or_fetch("provider", fetch)


@pytest.mark.asyncio
async def test_invalidated_fetch_failure_is_not_retained_as_cooldown() -> None:
    cache = ProviderModelListCache()
    failure = AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")
    calls = 0

    async def fetch() -> list[Model]:
        nonlocal calls
        calls += 1
        if calls == 1:
            cache.invalidate("provider")
            raise failure
        return [_model("fresh")]

    with pytest.raises(AppException, match="Provider is inactive"):
        await cache.get_or_fetch("provider", fetch)

    snapshot = await cache.get_or_fetch("provider", fetch)
    assert snapshot.models == (_model("fresh"),)
    assert calls == 2


@pytest.mark.asyncio
async def test_failed_refresh_uses_failure_cooldown_without_serving_expired_success() -> None:
    now = 0.0
    calls = 0

    async def fetch() -> list[Model]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return [_model("initial")]
        raise AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")

    cache = ProviderModelListCache(ttl_seconds=5.0, failure_cooldown_seconds=2.0, clock=lambda: now)

    snapshot = await cache.get_or_fetch("provider", fetch)
    assert snapshot.models == (_model("initial"),)
    now = 6.0
    with pytest.raises(AppException, match="Provider is inactive"):
        await cache.get_or_fetch("provider", fetch)
    assert calls == 2

    now = 7.0
    with pytest.raises(AppException, match="Provider is inactive"):
        await cache.get_or_fetch("provider", fetch)
    assert calls == 2

    now = 8.0
    with pytest.raises(AppException, match="Provider is inactive"):
        await cache.get_or_fetch("provider", fetch)
    assert calls == 3
