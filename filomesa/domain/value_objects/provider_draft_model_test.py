"""Contracts for testing an unsaved provider draft."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, model_validator

from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapCompatibility


class ProviderDraftModelTestWarningCode(StrEnum):
    """Closed warning vocabulary for safe partial draft-test results."""

    MODEL_ENTRY_SKIPPED = "model_entry_skipped"


class ProviderDraftModelTestResult(BaseModel):
    """Adapter result containing only safe provider-local model identifiers."""

    models: list[ProviderModelId]
    warnings: list[ProviderDraftModelTestWarningCode]


class ProviderDraftModelTestStatus(StrEnum):
    """Outcome of the model-list probe, independent of version eligibility."""

    SUCCESS = "success"
    ERROR = "error"


class ProviderDraftModelTestErrorCode(StrEnum):
    """Closed error vocabulary for structured draft model-test failures."""

    TIMEOUT = "error.provider.draftTestTimeout"
    UPSTREAM_UNAVAILABLE = "error.provider.draftTestUpstreamUnavailable"
    MALFORMED_RESPONSE = "error.provider.draftTestMalformedResponse"


class ProviderDraftModelTestOutcome(BaseModel):
    """Complete draft-test result: model probe outcome plus llama-swap compatibility."""

    models: list[ProviderModelId]
    warnings: list[ProviderDraftModelTestWarningCode]
    model_test_status: ProviderDraftModelTestStatus
    model_test_error_code: ProviderDraftModelTestErrorCode | None = None
    llama_swap_compatibility: LlamaSwapCompatibility | None = None

    @model_validator(mode="after")
    def _validate_model_outcome(self) -> Self:
        if self.model_test_status is ProviderDraftModelTestStatus.SUCCESS:
            consistent = self.model_test_error_code is None
        else:
            consistent = self.model_test_error_code is not None and not self.models and not self.warnings
        if not consistent:
            raise ValueError("draft model test outcome fields are inconsistent")
        return self


__all__ = [
    "ProviderDraftModelTestOutcome",
    "ProviderDraftModelTestErrorCode",
    "ProviderDraftModelTestResult",
    "ProviderDraftModelTestStatus",
    "ProviderDraftModelTestWarningCode",
]
