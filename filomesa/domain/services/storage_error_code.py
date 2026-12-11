"""Provider error-code extraction shared by storage adapters and use cases."""

from collections.abc import Mapping

from pydantic import TypeAdapter

_STORAGE_ERROR_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


def extract_storage_error_code(error: BaseException) -> str | None:
    """Return a provider error code from a boto-shaped exception response."""
    response = getattr(error, "response", None)
    if not isinstance(response, Mapping):
        return None
    response_dict = _STORAGE_ERROR_ADAPTER.validate_python(response)
    provider_error = response_dict.get("Error")
    if not isinstance(provider_error, Mapping):
        return None
    provider_error_dict = _STORAGE_ERROR_ADAPTER.validate_python(provider_error)
    code = provider_error_dict.get("Code")
    return code if isinstance(code, str) else None


__all__ = ["extract_storage_error_code"]
