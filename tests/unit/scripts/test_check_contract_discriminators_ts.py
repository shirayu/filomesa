"""Tests for check_contract_discriminators.check_ts_types (API and workflow)."""

from __future__ import annotations

from pathlib import Path

from scripts.lint.py.contracts.check_contract_discriminators import _FRONTEND_WORKFLOW_TYPES, check_ts_types

_API_TYPES_REL = Path("frontend/src/types/api/types.gen.ts")

_ALL_VALID_TS = """\
export type TextPart = {
    type: 'text';
    text: string;
};

export type ImagePart = {
    type: 'image';
    key: string;
    media_type: string;
};

export type InputAudioPart = {
    type: 'input_audio';
    key: string;
    media_type: string;
    format: string;
};

export type OutputAudioPart = {
    type: 'output_audio';
    key: string;
    media_type: string;
};

export type DocumentPart = {
    type: 'document';
    key: string;
    media_type: string;
};
"""

_ALL_VALID_WORKFLOW_TS = """\
export type TextPart = {
  type: "text";
  text: string;
};
export type ImagePart = {
  type: "image";
  key: string;
  media_type: string;
};
export type InputAudioPart = {
  type: "input_audio";
  key: string;
  media_type: string;
  format: string;
};
export type OutputAudioPart = {
  type: "output_audio";
  key: string;
  media_type: string;
};
export type DocumentPart = {
  type: "document";
  key: string;
  media_type: string;
};
"""


def _write_api(tmp_path: Path, body: str) -> None:
    p = tmp_path / _API_TYPES_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


def _write_workflow(tmp_path: Path, body: str) -> None:
    p = tmp_path / _FRONTEND_WORKFLOW_TYPES
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


class TestCheckTsTypesApi:
    def test_passes_on_real_file(self) -> None:
        root = Path(__file__).resolve().parents[3]
        assert check_ts_types(root, _API_TYPES_REL) == []

    def test_passes_all_valid(self, tmp_path: Path) -> None:
        _write_api(tmp_path, _ALL_VALID_TS)
        assert check_ts_types(tmp_path, _API_TYPES_REL) == []

    def test_ignores_non_part_types(self, tmp_path: Path) -> None:
        _write_api(tmp_path, _ALL_VALID_TS + "\nexport type OtherStuff = {\n    type?: string;\n};\n")
        assert check_ts_types(tmp_path, _API_TYPES_REL) == []

    def test_fails_when_file_missing(self, tmp_path: Path) -> None:
        v = check_ts_types(tmp_path, _API_TYPES_REL)
        assert any("cannot read file" in x.message for x in v)

    def test_fails_optional_type_field(self, tmp_path: Path) -> None:
        _write_api(tmp_path, "export type TextPart = {\n    type?: 'text';\n    text: string;\n};\n")
        v = check_ts_types(tmp_path, _API_TYPES_REL)
        assert any("optional" in x.message for x in v)

    def test_fails_wrong_literal_value(self, tmp_path: Path) -> None:
        _write_api(tmp_path, "export type TextPart = {\n    type: 'wrong';\n    text: string;\n};\n")
        v = check_ts_types(tmp_path, _API_TYPES_REL)
        assert any("expected 'text'" in x.message for x in v)


class TestCheckTsTypesWorkflow:
    def test_passes_on_real_file(self) -> None:
        root = Path(__file__).resolve().parents[3]
        assert check_ts_types(root, _FRONTEND_WORKFLOW_TYPES) == []

    def test_passes_all_valid(self, tmp_path: Path) -> None:
        _write_workflow(tmp_path, _ALL_VALID_WORKFLOW_TS)
        assert check_ts_types(tmp_path, _FRONTEND_WORKFLOW_TYPES) == []

    def test_fails_optional_in_workflow(self, tmp_path: Path) -> None:
        _write_workflow(tmp_path, 'export type TextPart = {\n  type?: "text";\n  text: string;\n};\n')
        v = check_ts_types(tmp_path, _FRONTEND_WORKFLOW_TYPES)
        assert any("optional" in x.message for x in v)
