"""Dependencies whose behavior changes for the isolated local app check."""

from fastapi import Request

from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.presentation.dependencies.infrastructure_dependencies import get_litellm_context_catalog_client


def get_optional_litellm_context_catalog_client(request: Request) -> LiteLLMContextCatalogLookup | None:
    """Disable catalog fallback and persistence for fake browser-check model listings."""
    if getattr(request.app.state, "browser_check_fake_startup", None) is not None:
        return None
    return get_litellm_context_catalog_client(request)
