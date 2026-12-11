"""Shared parsing for reasoned lint exemptions in Python comments."""

from __future__ import annotations

from io import StringIO
from textwrap import dedent
from tokenize import COMMENT, TokenError, generate_tokens


class Exemption:
    """A parsed ``lint: allow-<rule> - <reason>`` directive."""

    __slots__ = ("rule", "reason")

    def __init__(self, rule: str, reason: str) -> None:
        self.rule = rule
        self.reason = reason

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Exemption):
            return NotImplemented
        return (self.rule, self.reason) == (other.rule, other.reason)

    def __hash__(self) -> int:
        return hash((self.rule, self.reason))

    def __repr__(self) -> str:
        return f"Exemption(rule={self.rule!r}, reason={self.reason!r})"


def _is_rule_character(character: str) -> bool:
    return character.isascii() and (character.islower() or character.isdigit() or character == "-")


def _parse_comment(comment: str) -> Exemption | None:
    body = comment.removeprefix("#").strip()
    directive, separator, reason = body.partition(" - ")
    if separator == "" or reason.strip() == "":
        return None
    prefix = "lint: "
    if not directive.startswith(prefix):
        return None
    rule = directive.removeprefix(prefix)
    if rule == "" or rule.startswith("-") or rule.endswith("-") or not all(_is_rule_character(char) for char in rule):
        return None
    return Exemption(rule=rule, reason=reason.strip())


def parse_python_exemption(source: str) -> Exemption | None:
    """Return the first valid directive from a real Python comment in ``source``."""
    for candidate in (source, dedent(source)):
        try:
            for token in generate_tokens(StringIO(candidate).readline):
                if token.type == COMMENT:
                    exemption = _parse_comment(token.string)
                    if exemption is not None:
                        return exemption
        except IndentationError, TokenError:
            continue
        if candidate == source:
            break
    return None


def line_allows_rule(exemption: Exemption | None, rule: str) -> bool:
    """Return whether ``exemption`` grants exactly ``rule``."""
    return exemption is not None and exemption.rule == rule
