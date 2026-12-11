"""Tests for FileWorkflowPresetRepository."""

import json
from pathlib import Path

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.workflow_presets.file_repository import FileWorkflowPresetRepository


def _make_workflow_json(workflow_id: str, name: str, preset_id: str = "ui/sample") -> dict[str, object]:
    return {
        "preset_id": preset_id,
        "version": "v2026-11-13 00:00 JST",
        "update_note": "Initial release.",
        "schema_version": 4,
        "id": workflow_id,
        "name": name,
        "enabled": True,
        "events": [
            {
                "id": "e1",
                "trigger": "trigger.chat.before_stream_start",
                "steps": [{"id": "s1", "type": "step.set.var", "params": {"name": "k", "value": "v"}}],
            }
        ],
    }


def test_loads_preset_from_valid_json(tmp_path: Path) -> None:
    category_dir = tmp_path / "ui"
    category_dir.mkdir()
    (category_dir / "my-workflow.json").write_text(
        json.dumps(_make_workflow_json("00000000-0000-4000-8000-000000000001", "My Workflow", "ui/my-workflow")),
        encoding="utf-8",
    )

    repo = FileWorkflowPresetRepository(tmp_path)
    presets = repo.list()

    assert len(presets) == 1
    assert presets[0].preset_id == "ui/my-workflow"
    assert presets[0].category == "ui"
    assert presets[0].workflow.name == "My Workflow"
    assert presets[0].version == "v2026-11-13 00:00 JST"
    assert presets[0].update_note == "Initial release."


def test_loads_preset_with_empty_select_value(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    category_dir = tmp_path / "before_stream_start"
    category_dir.mkdir()
    payload = _make_workflow_json(
        "00000000-0000-4000-8000-000000000004", "Auto Detect", "before_stream_start/auto-detect"
    )
    payload["inputs"] = {
        "source_language": {
            "type": "select",
            "label": "Source language",
            "default": "",
            "options": [
                {"value": "", "label": "Auto-detect"},
                {"value": "ja", "label": "Japanese"},
            ],
        }
    }
    (category_dir / "auto-detect.json").write_text(json.dumps(payload), encoding="utf-8")

    repo = FileWorkflowPresetRepository(tmp_path)

    assert repo.get_by_id("before_stream_start/auto-detect") is not None
    assert "Skipping invalid workflow preset file" not in caplog.text


def test_skips_invalid_json_raises_when_no_valid_presets(tmp_path: Path) -> None:
    category_dir = tmp_path / "ui"
    category_dir.mkdir()
    (category_dir / "bad.json").write_text("{ not valid json }", encoding="utf-8")

    with pytest.raises(AppException, match="No valid workflow presets found"):
        FileWorkflowPresetRepository(tmp_path)


def test_skips_file_with_unexpected_depth_raises_when_no_valid_presets(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    (nested / "deep.json").write_text(
        json.dumps(_make_workflow_json("00000000-0000-4000-8000-000000000002", "Deep")),
        encoding="utf-8",
    )

    with pytest.raises(AppException, match="No valid workflow presets found"):
        FileWorkflowPresetRepository(tmp_path)


def test_get_by_id_returns_preset(tmp_path: Path) -> None:
    cat = tmp_path / "before_stream_start"
    cat.mkdir()
    (cat / "edit-mode.json").write_text(
        json.dumps(
            _make_workflow_json("00000000-0000-4000-8000-000000000003", "Edit Mode", "before_stream_start/edit-mode")
        ),
        encoding="utf-8",
    )

    repo = FileWorkflowPresetRepository(tmp_path)
    result = repo.get_by_id("before_stream_start/edit-mode")
    assert result is not None
    assert result.preset_id == "before_stream_start/edit-mode"


def test_get_by_id_returns_none_for_missing(tmp_path: Path) -> None:
    cat = tmp_path / "ui"
    cat.mkdir()
    (cat / "existing.json").write_text(
        json.dumps(_make_workflow_json("00000000-0000-4000-8000-000000000099", "Existing", "ui/existing")),
        encoding="utf-8",
    )

    repo = FileWorkflowPresetRepository(tmp_path)
    assert repo.get_by_id("ui/nonexistent") is None


def test_nonexistent_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(AppException, match="Workflow presets directory not found"):
        FileWorkflowPresetRepository(tmp_path / "does-not-exist")


def test_multiple_categories(tmp_path: Path) -> None:
    for cat, stem, wid in [
        ("ui", "a", "00000000-0000-4000-8000-000000000010"),
        ("before_stream_start", "b", "00000000-0000-4000-8000-000000000011"),
    ]:
        d = tmp_path / cat
        d.mkdir(exist_ok=True)
        (d / f"{stem}.json").write_text(json.dumps(_make_workflow_json(wid, stem, f"{cat}/{stem}")), encoding="utf-8")

    repo = FileWorkflowPresetRepository(tmp_path)
    ids = {p.preset_id for p in repo.list()}
    assert ids == {"ui/a", "before_stream_start/b"}


def test_explicit_preset_id_survives_path_move(tmp_path: Path) -> None:
    category = tmp_path / "renamed"
    category.mkdir()
    payload = _make_workflow_json("00000000-0000-4000-8000-000000000012", "Moved")
    (category / "new-file-name.json").write_text(json.dumps(payload), encoding="utf-8")

    repo = FileWorkflowPresetRepository(tmp_path)

    assert repo.get_by_id("ui/sample") is not None


def test_source_fingerprint_ignores_instance_id_and_enabled(tmp_path: Path) -> None:
    category = tmp_path / "ui"
    category.mkdir()
    first = _make_workflow_json("00000000-0000-4000-8000-000000000013", "Same")
    second = {**first, "id": "00000000-0000-4000-8000-000000000014", "enabled": False}
    (category / "a.json").write_text(json.dumps({**first, "preset_id": "ui/a"}), encoding="utf-8")
    (category / "b.json").write_text(json.dumps({**second, "preset_id": "ui/b"}), encoding="utf-8")

    presets = FileWorkflowPresetRepository(tmp_path).list()

    assert presets[0].source_fingerprint == presets[1].source_fingerprint
