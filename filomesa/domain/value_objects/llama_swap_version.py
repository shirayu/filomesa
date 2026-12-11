"""llama-swap release-version eligibility policy shared by draft tests and config readback."""

from enum import StrEnum
from typing import Annotated, Final, Self

from pydantic import BaseModel, Field, model_validator

LlamaSwapVersionText = Annotated[str, Field(min_length=1, description="llama-swap version string")]

_RELEASE_PREFIX: Final = "v"
_MINIMUM_SUPPORTED_RELEASE: Final = 278

LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION: Final[LlamaSwapVersionText] = f"{_RELEASE_PREFIX}{_MINIMUM_SUPPORTED_RELEASE}"


class LlamaSwapEligibility(StrEnum):
    """Whether an upstream version is supported by llama-swap integration."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class LlamaSwapEligibilityReason(StrEnum):
    """Safe reasons for an unsupported or unknown eligibility."""

    BELOW_MINIMUM = "below_minimum"
    VERSION_MISSING = "version_missing"
    VERSION_UNPARSEABLE = "version_unparseable"
    VERSION_TIMEOUT = "version_timeout"
    VERSION_UPSTREAM_UNAVAILABLE = "version_upstream_unavailable"
    VERSION_MALFORMED_RESPONSE = "version_malformed_response"


class LlamaSwapCompatibility(BaseModel):
    """Version-derived eligibility of one llama-swap upstream."""

    actual_version: LlamaSwapVersionText | None
    eligibility: LlamaSwapEligibility
    minimum_supported_version: LlamaSwapVersionText
    reason: LlamaSwapEligibilityReason | None

    @model_validator(mode="after")
    def _validate_consistency(self) -> Self:
        if self.eligibility is LlamaSwapEligibility.SUPPORTED:
            consistent = self.reason is None and self.actual_version is not None
        elif self.eligibility is LlamaSwapEligibility.UNSUPPORTED:
            consistent = self.reason is LlamaSwapEligibilityReason.BELOW_MINIMUM and self.actual_version is not None
        else:
            consistent = self.reason is not None and self.reason is not LlamaSwapEligibilityReason.BELOW_MINIMUM
        if not consistent:
            raise ValueError("llama-swap compatibility fields are inconsistent")
        return self


def _compatibility(
    eligibility: LlamaSwapEligibility,
    *,
    actual_version: str | None,
    reason: LlamaSwapEligibilityReason | None,
) -> LlamaSwapCompatibility:
    return LlamaSwapCompatibility(
        actual_version=actual_version,
        eligibility=eligibility,
        minimum_supported_version=LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION,
        reason=reason,
    )


def unknown_llama_swap_compatibility(
    reason: LlamaSwapEligibilityReason,
    *,
    actual_version: str | None = None,
) -> LlamaSwapCompatibility:
    """Build an unknown result, keeping the version text when one was received."""
    return _compatibility(LlamaSwapEligibility.UNKNOWN, actual_version=actual_version, reason=reason)


def evaluate_llama_swap_version(version: str) -> LlamaSwapCompatibility:
    """Classify a received version text; only ASCII ``v`` + decimal digits is comparable."""
    digits = version[len(_RELEASE_PREFIX) :]
    if not (version.startswith(_RELEASE_PREFIX) and digits.isascii() and digits.isdecimal()):
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_UNPARSEABLE, actual_version=version)
    try:
        release = int(digits)
    except ValueError:
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_UNPARSEABLE, actual_version=version)
    if release < _MINIMUM_SUPPORTED_RELEASE:
        return _compatibility(
            LlamaSwapEligibility.UNSUPPORTED,
            actual_version=version,
            reason=LlamaSwapEligibilityReason.BELOW_MINIMUM,
        )
    return _compatibility(LlamaSwapEligibility.SUPPORTED, actual_version=version, reason=None)


__all__ = [
    "LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION",
    "LlamaSwapCompatibility",
    "LlamaSwapEligibility",
    "LlamaSwapEligibilityReason",
    "LlamaSwapVersionText",
    "evaluate_llama_swap_version",
    "unknown_llama_swap_compatibility",
]
