"""Literal-fixture tests for the llama-swap version eligibility policy."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.llama_swap_version import (
    LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION,
    LlamaSwapCompatibility,
    LlamaSwapEligibility,
    LlamaSwapEligibilityReason,
    evaluate_llama_swap_version,
)


def test_minimum_supported_version_is_independently_fixed() -> None:
    assert LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION == "v278"


@pytest.mark.parametrize(
    ("version", "eligibility", "reason"),
    [
        ("v1", "unsupported", "below_minimum"),
        ("v277", "unsupported", "below_minimum"),
        ("v0262", "unsupported", "below_minimum"),
        ("v278", "supported", None),
        ("v1000", "supported", None),
        ("v", "unknown", "version_unparseable"),
        ("263", "unknown", "version_unparseable"),
        ("V263", "unknown", "version_unparseable"),
        ("v263-dirty", "unknown", "version_unparseable"),
        ("v263.1", "unknown", "version_unparseable"),
        ("dev", "unknown", "version_unparseable"),
        (" v263", "unknown", "version_unparseable"),
        ("v\uff12\uff16\uff13", "unknown", "version_unparseable"),
        ("v\u0663\u0666\u0663", "unknown", "version_unparseable"),
        ("v" + "9" * 5000, "unknown", "version_unparseable"),
    ],
)
def test_version_text_classification(version: str, eligibility: str, reason: str | None) -> None:
    result = evaluate_llama_swap_version(version)

    assert result.model_dump(mode="json") == {
        "actual_version": version,
        "eligibility": eligibility,
        "minimum_supported_version": "v278",
        "reason": reason,
    }


@pytest.mark.parametrize(
    "fields",
    [
        {"eligibility": LlamaSwapEligibility.SUPPORTED},
        {
            "eligibility": LlamaSwapEligibility.SUPPORTED,
            "actual_version": "v263",
            "reason": LlamaSwapEligibilityReason.VERSION_MISSING,
        },
        {"eligibility": LlamaSwapEligibility.UNSUPPORTED, "actual_version": "v262"},
        {
            "eligibility": LlamaSwapEligibility.UNSUPPORTED,
            "actual_version": "v262",
            "reason": LlamaSwapEligibilityReason.VERSION_TIMEOUT,
        },
        {"eligibility": LlamaSwapEligibility.UNKNOWN},
        {"eligibility": LlamaSwapEligibility.UNKNOWN, "reason": LlamaSwapEligibilityReason.BELOW_MINIMUM},
    ],
)
def test_inconsistent_compatibility_is_rejected(fields: dict[str, object]) -> None:
    payload: dict[str, object] = {"actual_version": None, "reason": None, "minimum_supported_version": "v278", **fields}
    with pytest.raises(ValidationError):
        LlamaSwapCompatibility.model_validate(payload)
