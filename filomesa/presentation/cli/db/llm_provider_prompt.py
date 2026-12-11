"""Shared LLM provider URL prompt used by database provisioning commands."""

import argparse

from filomesa.domain.constants import ContainerBootstrapLLMProviderDefaults
from filomesa.infrastructure.console import rich_console

_DEFAULT_LLM_PROVIDER_BASE_URL = ContainerBootstrapLLMProviderDefaults.BASE_URL
_DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL = ContainerBootstrapLLMProviderDefaults.MODEL_MANAGEMENT_URL


def resolve_llm_provider_urls(args: argparse.Namespace) -> tuple[str, str]:
    """Resolve LLM provider URLs from CLI args or an interactive prompt."""
    base_url = getattr(args, "llm_provider_base_url", None)
    model_management_url = getattr(args, "llm_provider_model_management_url", None)
    is_non_interactive = bool(
        getattr(args, "non_interactive", False)
        or (getattr(args, "admin_username", None) and getattr(args, "admin_password", None))
    )

    if not base_url:
        if is_non_interactive:
            base_url = _DEFAULT_LLM_PROVIDER_BASE_URL
        else:
            input_base_url = rich_console.get_input(
                "LLM provider base URL",
                default=_DEFAULT_LLM_PROVIDER_BASE_URL,
            ).strip()
            base_url = input_base_url or _DEFAULT_LLM_PROVIDER_BASE_URL

    if not model_management_url:
        if is_non_interactive:
            model_management_url = _DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL
        else:
            input_model_management_url = rich_console.get_input(
                "LLM provider model management URL",
                default=_DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL,
            ).strip()
            model_management_url = input_model_management_url or _DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL

    return base_url, model_management_url


__all__ = ["resolve_llm_provider_urls"]
