"""File-based workflow preset repository."""

import hashlib
import json
import logging
from pathlib import Path

from pydantic import TypeAdapter

from filomesa.domain.errors.codes import ServerErrorCode, build_app_exception
from filomesa.domain.value_objects.workflow_definition import load_workflow_definition
from filomesa.domain.value_objects.workflow_preset import (
    WorkflowPreset,
    WorkflowPresetCatalogMetadata,
    WorkflowPresetId,
)

logger = logging.getLogger(__name__)


class FileWorkflowPresetRepository:
    """Loads workflow presets from JSON files on disk at startup."""

    def __init__(self, presets_dir: Path) -> None:
        self._presets: list[WorkflowPreset] = []
        self._index: dict[str, WorkflowPreset] = {}
        self._load(presets_dir)

    def _load(self, presets_dir: Path) -> None:
        if not presets_dir.is_dir():
            raise build_app_exception(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"Workflow presets directory not found: {presets_dir}",
            )

        for json_file in sorted(presets_dir.rglob("*.json")):
            try:
                relative = json_file.relative_to(presets_dir)
                parts = relative.parts
                if len(parts) != 2:
                    logger.warning("Skipping preset file with unexpected depth: %s", json_file)
                    continue

                category = parts[0]
                raw = TypeAdapter(dict[str, object]).validate_python(json.loads(json_file.read_text(encoding="utf-8")))
                catalog_metadata = WorkflowPresetCatalogMetadata.model_validate(
                    {
                        "preset_id": raw.pop("preset_id"),
                        "version": raw.pop("version"),
                        "update_note": raw.pop("update_note"),
                    }
                )
                fingerprint_source = {
                    key: value for key, value in raw.items() if key not in {"id", "enabled", "preset_origin"}
                }
                source_fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_source, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest()
                workflow = load_workflow_definition(raw)
                preset = WorkflowPreset(
                    preset_id=catalog_metadata.preset_id,
                    category=category,
                    version=catalog_metadata.version,
                    update_note=catalog_metadata.update_note,
                    source_fingerprint=source_fingerprint,
                    workflow=workflow,
                )
                self._presets.append(preset)
                self._index[preset.preset_id] = preset
                logger.debug("Loaded workflow preset: %s", preset.preset_id)
            except Exception:
                logger.warning("Skipping invalid workflow preset file: %s", json_file, exc_info=True)

        if not self._presets:
            raise build_app_exception(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"No valid workflow presets found in: {presets_dir}",
            )

        logger.info("Loaded %d workflow preset(s) from %s", len(self._presets), presets_dir)

    def list(self) -> list[WorkflowPreset]:
        return list(self._presets)

    def get_by_id(self, preset_id: WorkflowPresetId) -> WorkflowPreset | None:
        return self._index.get(preset_id)
