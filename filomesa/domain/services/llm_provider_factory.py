"""Factory contract for creating a provider from domain configuration."""

from collections.abc import Callable

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.services.llm_provider import LLMProviderInterface

LLMProviderFactory = Callable[[ProviderConfig, str | None], LLMProviderInterface]

__all__ = ["LLMProviderFactory"]
