"""Tests for check_contract_discriminators.check_zod."""

from __future__ import annotations

from pathlib import Path

from scripts.lint.py.contracts.check_contract_discriminators import check_zod

_ZOD_REL = Path("frontend/src/types/api/zod.gen.ts")

_ALL_VALID_ZOD = """\
export const zTextPart = z.object({
    type: z.literal('text'),
    text: z.string()
});
export const zImagePart = z.object({
    type: z.literal('image'),
    key: z.string(),
    media_type: z.string()
});
export const zInputAudioPart = z.object({
    type: z.literal('input_audio'),
    key: z.string(),
    media_type: z.string(),
    format: z.string()
});
export const zOutputAudioPart = z.object({
    type: z.literal('output_audio'),
    key: z.string(),
    media_type: z.string()
});
export const zDocumentPart = z.object({
    type: z.literal('document'),
    key: z.string(),
    media_type: z.string()
});
"""


def _write(tmp_path: Path, body: str) -> None:
    p = tmp_path / _ZOD_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


class TestCheckZod:
    def test_passes_on_real_file(self) -> None:
        root = Path(__file__).resolve().parents[3]
        assert check_zod(root) == []

    def test_passes_all_valid(self, tmp_path: Path) -> None:
        _write(tmp_path, _ALL_VALID_ZOD)
        assert check_zod(tmp_path) == []

    def test_ignores_non_part_schemas(self, tmp_path: Path) -> None:
        extra = "\nexport const zOtherThing = z.object({\n    type: z.string().optional()\n});\n"
        _write(tmp_path, _ALL_VALID_ZOD + extra)
        assert check_zod(tmp_path) == []

    def test_fails_when_file_missing(self, tmp_path: Path) -> None:
        v = check_zod(tmp_path)
        assert any("cannot read file" in x.message for x in v)

    def test_fails_optional_literal(self, tmp_path: Path) -> None:
        _write(
            tmp_path,
            "export const zTextPart = z.object({\n    type: z.literal('text').optional(),\n    text: z.string()\n});\n",
        )
        v = check_zod(tmp_path)
        assert any("optional" in x.message for x in v)

    def test_fails_wrong_literal_value(self, tmp_path: Path) -> None:
        _write(
            tmp_path,
            "export const zTextPart = z.object({\n    type: z.literal('wrong'),\n    text: z.string()\n});\n",
        )
        v = check_zod(tmp_path)
        assert any("expected 'text'" in x.message for x in v)

    def test_fails_non_literal_type(self, tmp_path: Path) -> None:
        _write(tmp_path, "export const zTextPart = z.object({\n    type: z.string(),\n    text: z.string()\n});\n")
        v = check_zod(tmp_path)
        assert any("non-literal" in x.message for x in v)

    def test_fails_missing_type_field(self, tmp_path: Path) -> None:
        _write(tmp_path, "export const zTextPart = z.object({\n    text: z.string()\n});\n")
        v = check_zod(tmp_path)
        assert any("no 'type' field" in x.message for x in v)
