"""Acceptance rules for Decision series: which message graphs the application can store and run.

A graph with any Decision content must consist of Decision messages only, across every branch. Graphs
without Decision content are not constrained here. The policy is pure over typed messages; callers load
the persisted graph and decide when to apply it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import DecisionInputPart, DecisionOutputPart, ImagePart
from filomesa.domain.value_objects.decision_question import DecisionChoiceQuestion
from filomesa.domain.value_objects.identifiers import MessageId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_one import (
    SystemOneChoiceAnswer,
    SystemOneNoulAnswer,
    SystemOneNoulQuestion,
    SystemOneScoreAnswer,
    SystemOneScoreQuestion,
)


def has_decision_content(message: ChatMessage) -> bool:
    return any(isinstance(part, (DecisionInputPart, DecisionOutputPart)) for part in message.parts)


def ensure_no_decision_content(messages: Sequence[ChatMessage]) -> None:
    """Reject normal chat generation over a graph that holds Decision content."""
    if any(has_decision_content(message) for message in messages):
        raise _invalid("Decision content cannot be used for normal chat generation")


def validate_decision_series(messages: Sequence[ChatMessage]) -> None:
    """Raise unless the whole graph is empty, free of Decision content, or a valid Decision series."""
    if not any(has_decision_content(message) for message in messages):
        return
    by_id: dict[MessageId, ChatMessage] = {}
    for message in messages:
        if message.id is None:
            raise _invalid("Messages must include identifiers before Decision series validation")
        by_id[message.id] = message
    for message in messages:
        _validate_message(message, by_id)


def _validate_message(message: ChatMessage, by_id: Mapping[MessageId, ChatMessage]) -> None:
    if message.role == MessageRole.USER:
        _validate_input_message(message, by_id)
    elif message.role == MessageRole.ASSISTANT:
        _validate_output_message(message, by_id)
    else:
        raise _invalid("A Decision series cannot contain messages other than Decision input and result")


def _validate_input_message(message: ChatMessage, by_id: Mapping[MessageId, ChatMessage]) -> None:
    input_parts = [part for part in message.parts if isinstance(part, DecisionInputPart)]
    if len(input_parts) != 1 or not all(isinstance(part, (DecisionInputPart, ImagePart)) for part in message.parts):
        raise _invalid("A Decision input message must hold exactly one Decision input and optional images")
    if message.parent_chat_message_id is None:
        return
    parent = by_id.get(message.parent_chat_message_id)
    if parent is None or not has_decision_content(parent):
        raise _invalid("A Decision input must follow a Decision input, a Decision result, or nothing")


def _validate_output_message(message: ChatMessage, by_id: Mapping[MessageId, ChatMessage]) -> None:
    if len(message.parts) != 1 or not isinstance(message.parts[0], DecisionOutputPart):
        raise _invalid("A Decision result message must hold exactly one Decision output")
    output = message.parts[0]
    parent = by_id.get(message.parent_chat_message_id) if message.parent_chat_message_id is not None else None
    parent_input = (
        next((part for part in parent.parts if isinstance(part, DecisionInputPart)), None) if parent else None
    )
    if parent is None or parent.role != MessageRole.USER or parent_input is None:
        raise _invalid("A Decision result must directly follow its Decision input")
    if output.model != parent_input.model:
        raise _invalid("A Decision result must use the model of its Decision input")
    if set(output.answers) != set(parent_input.questions):
        raise _invalid("A Decision result must answer exactly the questions of its Decision input")
    for question_id, question in parent_input.questions.items():
        if not _answer_fits_question(question, output.answers[question_id]):
            raise _invalid(f"The answer to question '{question_id}' does not fit its question")


def _answer_fits_question(question: object, answer: object) -> bool:
    if isinstance(question, DecisionChoiceQuestion) and isinstance(answer, SystemOneChoiceAnswer):
        names = {option.name for option in question.options}
        return answer.choice in names and set(answer.probabilities) == names
    if isinstance(question, SystemOneScoreQuestion) and isinstance(answer, SystemOneScoreAnswer):
        levels = len(question.criteria)
        return len(answer.legend) == levels and len(answer.probabilities) == levels
    return isinstance(question, SystemOneNoulQuestion) and isinstance(answer, SystemOneNoulAnswer)


def _invalid(message: str) -> AppException:
    return AppException(ValidationErrorCode.FIELD_INVALID, message)
