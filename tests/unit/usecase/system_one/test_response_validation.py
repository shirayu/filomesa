"""Request-relative System One response validation with literal fixtures."""

from typing import Any

import pytest
from pydantic import TypeAdapter

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_one import SystemOneQuestion, SystemOneQuestionId
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderResponse
from filomesa.usecase.system_one.response_validation import validate_system_one_response

_QUESTIONS_ADAPTER: TypeAdapter[dict[SystemOneQuestionId, SystemOneQuestion]] = TypeAdapter(
    dict[SystemOneQuestionId, SystemOneQuestion]
)
_USAGE = {"input_tokens": 3, "output_tokens": 0}

_QUESTIONS = _QUESTIONS_ADAPTER.validate_python(
    {
        "route": {"type": "choice", "instructions": "Team?", "criteria": {"billing": None, "shipping": None}},
        "urgency": {"type": "score", "instructions": "Urgent?", "criteria": ["low", "mid", "high"]},
        "angry": {"type": "noul", "instructions": "Angry?"},
    }
)


def _answers() -> dict[str, Any]:
    return {
        "route": {"type": "choice", "choice": "billing", "probabilities": {"billing": 0.75, "shipping": 0.25}},
        "urgency": {
            "type": "score",
            "score": 1.5,
            "legend": ["low", "mid", "high"],
            "probabilities": [0.25, 0.5, 0.25],
        },
        "angry": {"type": "noul", "noul": 0.4},
    }


def _validate(answers: dict[str, Any]) -> None:
    response = SystemOneProviderResponse.model_validate({"answers": answers, "usage": _USAGE})
    validate_system_one_response(_QUESTIONS, response)


def _assert_rejected(answers: dict[str, Any]) -> None:
    with pytest.raises(AppException) as raised:
        _validate(answers)
    assert raised.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID


def test_matching_answers_are_accepted() -> None:
    assert _validate(_answers()) is None


def test_missing_and_extra_question_ids_are_rejected() -> None:
    missing = _answers()
    del missing["angry"]
    _assert_rejected(missing)
    extra = _answers()
    extra["surprise"] = {"type": "noul", "noul": 0.1}
    _assert_rejected(extra)


def test_answer_type_must_match_question_type() -> None:
    answers = _answers()
    answers["angry"] = {"type": "choice", "choice": "a", "probabilities": {"a": 1.0}}
    _assert_rejected(answers)


def test_choice_must_select_a_submitted_option_with_exact_probability_keys() -> None:
    unknown_choice = _answers()
    unknown_choice["route"]["choice"] = "legal"
    _assert_rejected(unknown_choice)
    extra_key = _answers()
    extra_key["route"]["probabilities"] = {"billing": 0.5, "shipping": 0.25, "legal": 0.25}
    _assert_rejected(extra_key)
    missing_key = _answers()
    missing_key["route"]["probabilities"] = {"billing": 1.0}
    _assert_rejected(missing_key)


def test_choice_must_match_a_highest_probability_option() -> None:
    answers = _answers()
    answers["route"]["choice"] = "shipping"
    _assert_rejected(answers)


def test_choice_may_match_either_option_when_highest_probability_is_tied() -> None:
    answers = _answers()
    answers["route"]["choice"] = "shipping"
    answers["route"]["probabilities"] = {"billing": 0.5, "shipping": 0.5}

    assert _validate(answers) is None


def test_score_levels_must_match_submitted_levels() -> None:
    short_legend = _answers()
    short_legend["urgency"]["legend"] = ["low", "mid"]
    _assert_rejected(short_legend)
    short_probabilities = _answers()
    short_probabilities["urgency"]["probabilities"] = [0.5, 0.5]
    _assert_rejected(short_probabilities)


@pytest.mark.parametrize(
    "legend",
    [["low", "middle", "high-ish"], ["mid", "low", "high"]],
)
def test_score_legend_must_match_submitted_criteria_in_order(legend: list[str]) -> None:
    answers = _answers()
    answers["urgency"]["legend"] = legend

    _assert_rejected(answers)


@pytest.mark.parametrize(("score", "accepted"), [(0.0, True), (2.0, True), (2.01, False)])
def test_fractional_score_must_stay_within_level_index_range(score: float, accepted: bool) -> None:
    answers = _answers()
    answers["urgency"]["score"] = score
    if accepted:
        assert _validate(answers) is None
    else:
        _assert_rejected(answers)


@pytest.mark.parametrize(
    ("total", "accepted"), [(1.0, True), (1.0099, True), (0.9901, True), (1.0101, False), (0.98, False)]
)
def test_distribution_sum_tolerance_boundaries(total: float, accepted: bool) -> None:
    answers = _answers()
    answers["route"]["probabilities"] = {"billing": total - 0.25, "shipping": 0.25}
    answers["urgency"]["probabilities"] = [0.25, total - 0.5, 0.25]
    if accepted:
        assert _validate(answers) is None
    else:
        _assert_rejected(answers)


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan"), float("inf")])
def test_non_finite_or_out_of_range_probabilities_never_decode(bad: float) -> None:
    answers = _answers()
    answers["angry"]["noul"] = bad
    with pytest.raises(ValueError, match="noul"):
        _validate(answers)
