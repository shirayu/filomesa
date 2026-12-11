"""Dependency provider for the process-local model-list cache."""

from fastapi import Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface


def get_provider_model_list_cache(request: Request) -> ProviderModelListCacheInterface:
    """Get the process-level provider model-list cache."""
    cache = getattr(request.app.state, "provider_model_list_cache", None)
    if cache is None:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "provider_model_list_cache not initialized")
    return cache
