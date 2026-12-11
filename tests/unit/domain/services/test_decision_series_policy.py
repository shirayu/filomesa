"""Decision series acceptance is decided by independent literal graphs, not by recomputing the policy."""

import uuid
from typing import Any

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.decision_series_policy import ensure_no_decision_content, validate_decision_series
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.message_role import MessageRole

_NOUL_INPUT: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": "s",
    "questions": {"q": {"type": "noul", "instructions": "Is it?"}},
}
_NOUL_OUTPUT: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "noul", "noul": 0.5}},
    "usage": {"input_tokens": 1, "output_tokens": 0},
}
_CHOICE_INPUT: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": "s",
    "questions": {"q": {"type": "choice", "instructions": "Kind?", "options": [{"name": "a"}, {"name": "b"}]}},
}
_CHOICE_OUTPUT: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "choice", "choice": "a", "probabilities": {"a": 0.6, "b": 0.4}}},
    "usage": {"input_tokens": 1, "output_tokens": 0},
}
_SCORE_INPUT: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": "s",
    "questions": {"q": {"type": "score", "instructions": "Rate", "criteria": ["bad", "ok", "good"]}},
}
_SCORE_OUTPUT: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "score", "score": 1.0, "legend": ["bad", "ok"], "probabilities": [0.5, 0.5]}},
    "usage": {"input_tokens": 1, "output_tokens": 0},
}
_TEXT: dict[str, Any] = {"type": "text", "text": "hello"}
_IMAGE: dict[str, Any] = {
    "type": "image",
    "media_type": "image/png",
    "media_asset_id": "00000000-0000-4000-8000-0000000000aa",
}


def _msg(name: int, role: MessageRole, parts: list[dict[str, Any]], parent: int | None = None) -> ChatMessage:
    return ChatMessage(
        id=uuid.UUID(int=name),
        role=role,
        parts=[parse_content_part(part) for part in parts],
        parent_chat_message_id=uuid.UUID(int=parent) if parent is not None else None,
    )


def _user(name: int, parts: list[dict[str, Any]], parent: int | None = None) -> ChatMessage:
    return _msg(name, MessageRole.USER, parts, parent)


def _assistant(name: int, parts: list[dict[str, Any]], parent: int | None = None) -> ChatMessage:
    return _msg(name, MessageRole.ASSISTANT, parts, parent)


def test_empty_and_normal_graphs_are_not_constrained() -> None:
    assert validate_decision_series([]) is None
    assert validate_decision_series([_user(1, [_TEXT]), _assistant(2, [_TEXT], 1), _user(3, [_TEXT], 2)]) is None


@pytest.mark.parametrize(
    "graph",
    [
        [_user(1, [_NOUL_INPUT])],
        [_user(1, [_NOUL_INPUT, _IMAGE]), _assistant(2, [_NOUL_OUTPUT], 1)],
        [_user(1, [_CHOICE_INPUT]), _assistant(2, [_CHOICE_OUTPUT], 1)],
        # consecutive inputs, input after a result, sibling results, and a second root
        [
            _user(1, [_NOUL_INPUT]),
            _user(2, [_NOUL_INPUT], 1),
            _assistant(3, [_NOUL_OUTPUT], 2),
            _assistant(4, [_NOUL_OUTPUT], 2),
            _user(5, [_NOUL_INPUT], 3),
            _user(6, [_NOUL_INPUT]),
        ],
    ],
)
def test_valid_decision_graphs_are_accepted(graph: list[ChatMessage]) -> None:
    assert validate_decision_series(graph) is None


@pytest.mark.parametrize(
    "graph",
    [
        # mixed across messages
        [_user(1, [_NOUL_INPUT]), _user(2, [_TEXT])],
        [_user(1, [_TEXT]), _user(2, [_NOUL_INPUT], 1)],
        # mixed across sibling branches
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_NOUL_OUTPUT], 1), _user(3, [_TEXT])],
        # mixed within a message
        [_user(1, [_NOUL_INPUT, _TEXT])],
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_NOUL_OUTPUT, _TEXT], 1)],
        # role and part counts
        [_user(1, [_NOUL_INPUT]), _user(2, [_IMAGE], 1)],
        [_user(1, [_NOUL_INPUT, _NOUL_INPUT])],
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_NOUL_OUTPUT, _NOUL_OUTPUT], 1)],
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_IMAGE], 1)],
        [_user(1, [_NOUL_INPUT]), _msg(2, MessageRole.SYSTEM, [_TEXT], 1)],
        # result parent
        [_assistant(1, [_NOUL_OUTPUT])],
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_NOUL_OUTPUT], 1), _assistant(3, [_NOUL_OUTPUT], 2)],
        [
            _user(1, [_NOUL_INPUT]),
            _user(2, [_NOUL_INPUT], 1),
            _assistant(3, [_NOUL_OUTPUT], 1),
            _assistant(4, [_NOUL_OUTPUT], 99),
        ],
        # result mismatches its input
        [_user(1, [{**_NOUL_INPUT, "model": "other/model"}]), _assistant(2, [_NOUL_OUTPUT], 1)],
        [
            _user(1, [{**_NOUL_INPUT, "questions": {"z": _NOUL_INPUT["questions"]["q"]}}]),
            _assistant(2, [_NOUL_OUTPUT], 1),
        ],
        [_user(1, [_CHOICE_INPUT]), _assistant(2, [_NOUL_OUTPUT], 1)],
        [_user(1, [_SCORE_INPUT]), _assistant(2, [_SCORE_OUTPUT], 1)],
        [_user(1, [_NOUL_INPUT]), _user(2, [_CHOICE_INPUT], 1), _assistant(3, [_NOUL_OUTPUT], 2)],
        # input parent that is not a Decision message
        [_user(1, [_NOUL_INPUT]), _assistant(2, [_TEXT], 1), _user(3, [_NOUL_INPUT], 2)],
    ],
)
def test_invalid_decision_graphs_are_rejected(graph: list[ChatMessage]) -> None:
    with pytest.raises(AppException):
        validate_decision_series(graph)


def test_decision_graph_with_unidentified_message_is_rejected() -> None:
    unidentified = ChatMessage(role=MessageRole.USER, parts=[parse_content_part(_NOUL_INPUT)])
    with pytest.raises(AppException):
        validate_decision_series([unidentified])


@pytest.mark.parametrize(
    "graph",
    [
        # parent id that is not part of the graph
        [_user(1, [_NOUL_INPUT], 99)],
        # parent exists but carries no Decision content; the input is listed first so the parent is checked second
        [_user(3, [_NOUL_INPUT], 2), _assistant(2, [_TEXT], 1), _user(1, [_TEXT])],
    ],
)
def test_decision_input_with_non_decision_parent_is_rejected(graph: list[ChatMessage]) -> None:
    with pytest.raises(AppException):
        validate_decision_series(graph)


def test_choice_answer_with_unknown_option_is_rejected() -> None:
    bad = {**_CHOICE_OUTPUT, "answers": {"q": {"type": "choice", "choice": "c", "probabilities": {"c": 1.0}}}}
    with pytest.raises(AppException):
        validate_decision_series([_user(1, [_CHOICE_INPUT]), _assistant(2, [bad], 1)])


def test_generation_guard_rejects_any_decision_content() -> None:
    ensure_no_decision_content([_user(1, [_TEXT])])
    with pytest.raises(AppException):
        ensure_no_decision_content([_user(1, [_TEXT]), _user(2, [_NOUL_INPUT])])
