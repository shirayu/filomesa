"""Tests for media-key contract lint."""

import ast
from pathlib import Path

import pytest

import scripts.lint.py.contracts.check_media_keys as check_media_keys
from scripts.lint.py.contracts.check_media_keys import MediaKeySemanticTypeFinder, check_file


def _issues(source: str) -> list[str]:
    finder = MediaKeySemanticTypeFinder("sample.py")
    finder.visit(ast.parse(source))
    return [message for _, message in finder.violations]


def test_accepts_semantic_owner_types() -> None:
    source = """
class MediaObjectInfo:
    key: MediaObjectKey

class MediaKeyBuilder:
    def pending(self) -> MediaObjectKey: ...
    def system_prefix(self) -> MediaObjectPrefix: ...

class MediaStorageInterface:
    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None: ...
"""

    assert _issues(source) == []


def test_rejects_primitive_owner_types() -> None:
    source = """
class ImagePart:
    variants: dict[str, str]

class MediaKeyBuilder:
    def pending(self) -> str: ...

class MediaStorageInterface:
    async def delete_prefix(self, prefix: str) -> None: ...
"""

    assert _issues(source) == [
        "ImagePart.variants must use dict[str, MediaObjectKey], found dict[str, str]",
        "MediaKeyBuilder.pending return must use MediaObjectKey, found str",
        "MediaStorageInterface.delete_prefix(prefix) must use MediaObjectPrefix, found str",
    ]


def test_rejects_missing_builder_and_storage_annotations() -> None:
    source = """
class MediaKeyBuilder:
    def generated(self): ...

class MediaStorageInterface:
    def list_objects(self, *, prefix): ...
"""

    assert _issues(source) == [
        "MediaKeyBuilder.generated return must use MediaObjectKey, found <missing>",
        "MediaStorageInterface.list_objects(prefix) must use MediaObjectPrefix | None, found <missing>",
    ]


def test_check_file_rejects_raw_media_literal(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text('key = "media/users/u1/message/m1/file.png"\n', encoding="utf-8")

    assert check_file(path) == [f"{path}:1: Raw media key literal found: media/users/u1/message/m1/file.png"]


def test_check_file_rejects_raw_media_f_string(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text('key = f"media/{user_id}/message/{message_id}"\n', encoding="utf-8")

    assert check_file(path) == [
        f'{path}:1: Raw media key literal found: f"media/..."',
        f"{path}:1: Raw media key literal found: media/",
    ]


def test_check_file_can_skip_literal_checks(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text('key = "media/legacy/path"\n', encoding="utf-8")

    assert check_file(path, check_literals=False) == []


def test_check_file_rejects_media_object_info_key_string(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        """
class MediaObjectInfo:
    key: str
""",
        encoding="utf-8",
    )

    assert check_file(path) == [f"{path}:3: MediaObjectInfo.key must use MediaObjectKey, found str"]


def test_check_file_rejects_move_primitive_keys(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        """
class MediaStorageInterface:
    async def move(self, src_key: str, dst_key: str) -> None: ...
""",
        encoding="utf-8",
    )

    assert check_file(path) == [
        f"{path}:3: MediaStorageInterface.move(src_key) must use MediaObjectKey, found str",
        f"{path}:3: MediaStorageInterface.move(dst_key) must use MediaObjectKey, found str",
    ]


def test_check_file_rejects_media_literal_template_constant(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text('template = "media/{user_id}/pending/{upload_id}"\n', encoding="utf-8")

    assert check_file(path) == [f"{path}:1: Raw media key literal found: media/{{user_id}}/pending/{{upload_id}}"]


def test_check_file_reports_parse_failure(tmp_path: Path) -> None:
    path = tmp_path / "broken.py"
    path.write_text("def broken(:\n", encoding="utf-8")

    issues = check_file(path)

    assert len(issues) == 1
    assert issues[0].startswith(f"{path}: Failed to parse:")


def test_main_reports_backend_contract_violations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script_path = tmp_path / "scripts" / "lint" / "py" / "contracts" / "check_media_keys.py"
    script_path.parent.mkdir(parents=True)
    backend = tmp_path / "filomesa"
    backend.mkdir()
    (backend / "bad.py").write_text('key = "media/raw/path"\n', encoding="utf-8")
    monkeypatch.setattr(check_media_keys, "__file__", str(script_path))

    exit_code = check_media_keys.main()
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Raw media key literal found: media/raw/path" in captured.out
