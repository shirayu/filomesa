"""Supported LLM provider types."""

from enum import StrEnum


class ProviderType(StrEnum):
    """Provider implementation and default capability contract."""

    OPENAI_COMPATIBLE = "openai_compatible"
    LLAMA_SWAP = "llama_swap"
    LLAMA_CPP = "llama_cpp"


__all__ = ["ProviderType"]
