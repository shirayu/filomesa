"""Tests for check_contract_discriminators.check_backend."""

from __future__ import annotations

from pathlib import Path

from scripts.lint.py.contracts.check_contract_discriminators import (
    _DISCRIMINATOR_EXEMPT_VARIANTS,
    CONTENT_PART_VARIANTS,
    check_backend,
)

_BACKEND_REL = Path("filomesa/domain/value_objects/content_part.py")

_ALL_VALID = """\
class TextPart:
    type: TextPartTypeField = Field(...)
    text: str

class TextAttachmentPart:
    type: TextAttachmentPartTypeField = Field(...)
    filename: str
    text: str

class ImagePart:
    type: ImagePartTypeField = Field(...)
    key: str
    media_type: str

class InputAudioPart:
    type: InputAudioPartTypeField = Field(...)
    key: str
    media_type: str
    format: str

class OutputAudioPart:
    type: OutputAudioPartTypeField = Field(...)
    key: str
    media_type: str

class DocumentPart:
    type: DocumentPartTypeField = Field(...)
    key: str
    media_type: str

class ReasoningPart:
    type: ReasoningPartTypeField = Field(...)
    thinking: str

class DecisionInputPart:
    type: DecisionInputPartTypeField = Field(...)
    model: str

class DecisionOutputPart:
    type: DecisionOutputPartTypeField = Field(...)
    model: str
"""


def _write(tmp_path: Path, body: str) -> None:
    p = tmp_path / _BACKEND_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


class TestCheckBackend:
    def test_passes_on_real_file(self) -> None:
        root = Path(__file__).resolve().parents[3]
        assert check_backend(root) == []

    def test_passes_all_valid(self, tmp_path: Path) -> None:
        _write(tmp_path, _ALL_VALID)
        assert check_backend(tmp_path) == []

    def test_ignores_non_part_classes(self, tmp_path: Path) -> None:
        _write(tmp_path, _ALL_VALID + "\nclass SomeHelper:\n    pass\n")
        assert check_backend(tmp_path) == []

    def test_fails_when_file_missing(self, tmp_path: Path) -> None:
        v = check_backend(tmp_path)
        assert any("cannot read file" in x.message for x in v)

    def test_fails_syntax_error(self, tmp_path: Path) -> None:
        _write(tmp_path, "def (:\n")
        v = check_backend(tmp_path)
        assert any("syntax error" in x.message for x in v)

    def test_fails_missing_type_field(self, tmp_path: Path) -> None:
        _write(tmp_path, "class TextPart:\n    text: str\n")
        v = check_backend(tmp_path)
        assert any("missing a 'type' field" in x.message for x in v)

    def test_fails_type_field_no_default(self, tmp_path: Path) -> None:
        _write(tmp_path, "class TextPart:\n    type: TextPartTypeField\n    text: str\n")
        v = check_backend(tmp_path)
        assert any("no default" in x.message for x in v)

    def test_fails_string_default(self, tmp_path: Path) -> None:
        _write(tmp_path, 'class TextPart:\n    type: TextPartTypeField = "text"\n    text: str\n')
        v = check_backend(tmp_path)
        assert any("must be Field(...)" in x.message for x in v)

    def test_fails_enum_value_default(self, tmp_path: Path) -> None:
        _write(tmp_path, "class TextPart:\n    type: TextPartTypeField = ContentPartType.TEXT\n    text: str\n")
        v = check_backend(tmp_path)
        assert any("must be Field(...)" in x.message for x in v)

    def test_fails_annotation_not_type_field_alias(self, tmp_path: Path) -> None:
        _write(tmp_path, "class TextPart:\n    type: ContentPartType = Field(...)\n    text: str\n")
        v = check_backend(tmp_path)
        assert any("*TypeField alias" in x.message for x in v)

    def test_fails_missing_variant_classes(self, tmp_path: Path) -> None:
        _write(tmp_path, "class TextPart:\n    type: TextPartTypeField = Field(...)\n    text: str\n")
        v = check_backend(tmp_path)
        missing = [x.message for x in v if "not found" in x.message]
        assert len(missing) == len(CONTENT_PART_VARIANTS) - 1

    def test_reasoning_part_is_registered(self) -> None:
        assert ("ReasoningPart", "reasoning") in CONTENT_PART_VARIANTS

    def test_unknown_part_is_exempt_not_registered(self) -> None:
        registered_names = {name for name, _ in CONTENT_PART_VARIANTS}
        assert "UnknownPart" not in registered_names
        assert "UnknownPart" in _DISCRIMINATOR_EXEMPT_VARIANTS

    def test_variants_cover_every_content_part_type(self) -> None:
        """Every ContentPartType enum member must be a checked variant.

        This is the drift guard: a new enum value (and its union arm) is picked
        up automatically, so the lint cannot silently skip a new part type.
        """
        from filomesa.domain.value_objects.content_part import ContentPartType

        listed_values = {value for _, value in CONTENT_PART_VARIANTS}
        enum_values = {member.value for member in ContentPartType}
        assert listed_values == enum_values

    def test_checked_and_exempt_are_disjoint(self) -> None:
        registered_names = {name for name, _ in CONTENT_PART_VARIANTS}
        assert registered_names.isdisjoint(_DISCRIMINATOR_EXEMPT_VARIANTS)
