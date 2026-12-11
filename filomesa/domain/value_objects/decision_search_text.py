"""Search-index text of Decision parts.

Decision parts stay typed in storage and are display content, never provider context. Only the
user-authored words and chosen option names are indexed for search.
"""

from __future__ import annotations

from filomesa.domain.value_objects.content_part import DecisionInputPart, DecisionOutputPart
from filomesa.domain.value_objects.decision_question import DecisionChoiceQuestion, DecisionQuestion
from filomesa.domain.value_objects.system_one import SystemOneChoiceAnswer, SystemOneScoreQuestion


def _question_search_words(question: DecisionQuestion) -> list[str]:
    if isinstance(question, DecisionChoiceQuestion):
        return [text for option in question.options for text in (option.name, option.description)]
    if isinstance(question, SystemOneScoreQuestion):
        return list(question.criteria)
    criteria = question.criteria
    return [] if criteria is None else [text for text in (criteria.true, criteria.false) if text]


def decision_input_search_text(part: DecisionInputPart) -> str:
    """User-authored words of a Decision request, without the fixed summary phrases, for the search index."""
    words = [part.state]
    for question in part.questions.values():
        words.append(question.instructions)
        words.extend(_question_search_words(question))
    return " ".join(word for word in words if word)


def decision_output_search_text(part: DecisionOutputPart) -> str:
    """Chosen option names of a Decision result; probabilities and fixed phrases are not searchable."""
    return " ".join(answer.choice for answer in part.answers.values() if isinstance(answer, SystemOneChoiceAnswer))
