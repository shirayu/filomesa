"""Request-relative validation of a System One provider response.

The provider adapter decodes structure only. This module checks that the answers correspond to
the questions that were actually submitted, so a malformed upstream answer fails before it is
returned to the caller or persisted by a consumer.
"""

import math
from collections.abc import Mapping

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_one import (
    SYSTEM_ONE_PROBABILITY_SUM_TOLERANCE,
    SystemOneAnswer,
    SystemOneChoiceAnswer,
    SystemOneChoiceQuestion,
    SystemOneNoulAnswer,
    SystemOneNoulQuestion,
    SystemOneQuestion,
    SystemOneQuestionId,
    SystemOneScoreAnswer,
    SystemOneScoreQuestion,
)
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderResponse


def _mismatch(key: SystemOneQuestionId, detail: str) -> AppException:
    return AppException(
        ProviderErrorCode.UPSTREAM_RESPONSE_INVALID,
        f"The provider answer for question '{key}' does not match the request: {detail}",
    )


def _require_unit_sum(key: SystemOneQuestionId, probabilities: list[float]) -> None:
    if not math.isclose(sum(probabilities), 1.0, rel_tol=0.0, abs_tol=SYSTEM_ONE_PROBABILITY_SUM_TOLERANCE):
        raise _mismatch(key, "probabilities do not sum to one")


def _validate_choice(
    key: SystemOneQuestionId, question: SystemOneChoiceQuestion, answer: SystemOneChoiceAnswer
) -> None:
    if answer.choice not in question.criteria:
        raise _mismatch(key, "selected option is not one of the submitted options")
    if set(answer.probabilities) != set(question.criteria):
        raise _mismatch(key, "probability keys differ from the submitted options")
    _require_unit_sum(key, list(answer.probabilities.values()))
    if answer.probabilities[answer.choice] < max(answer.probabilities.values()):
        raise _mismatch(key, "selected option does not have the highest probability")


def _validate_score(key: SystemOneQuestionId, question: SystemOneScoreQuestion, answer: SystemOneScoreAnswer) -> None:
    levels = len(question.criteria)
    if len(answer.legend) != levels or len(answer.probabilities) != levels:
        raise _mismatch(key, "level count differs from the submitted levels")
    if answer.legend != question.criteria:
        raise _mismatch(key, "legend differs from the submitted levels")
    if answer.score > levels - 1:
        raise _mismatch(key, "score is outside the submitted level range")
    _require_unit_sum(key, answer.probabilities)


def _validate_answer(key: SystemOneQuestionId, question: SystemOneQuestion, answer: SystemOneAnswer) -> None:
    if isinstance(question, SystemOneChoiceQuestion) and isinstance(answer, SystemOneChoiceAnswer):
        _validate_choice(key, question, answer)
    elif isinstance(question, SystemOneScoreQuestion) and isinstance(answer, SystemOneScoreAnswer):
        _validate_score(key, question, answer)
    elif isinstance(question, SystemOneNoulQuestion) and isinstance(answer, SystemOneNoulAnswer):
        return
    else:
        raise _mismatch(key, "answer type differs from the question type")


def validate_system_one_response(
    questions: Mapping[SystemOneQuestionId, SystemOneQuestion],
    response: SystemOneProviderResponse,
) -> None:
    """Raise the canonical upstream-response error unless every answer matches its question."""
    if set(response.answers) != set(questions):
        raise AppException(
            ProviderErrorCode.UPSTREAM_RESPONSE_INVALID,
            "The provider answered a different set of questions than was submitted",
        )
    for key, question in questions.items():
        _validate_answer(key, question, response.answers[key])
