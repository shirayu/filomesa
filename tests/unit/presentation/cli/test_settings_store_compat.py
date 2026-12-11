from pathlib import Path

from filomesa.presentation.cli.settings import FileCLISettingsStore


def test_settings_store_loads_legacy_payload_without_new_fields(tmp_path: Path) -> None:
    settings_path = tmp_path / "cli_settings.json"
    settings_path.write_text('{"version": 1, "output_format": "json"}', encoding="utf-8")

    settings = FileCLISettingsStore(settings_path=settings_path).load()

    assert settings is not None
    assert settings.default_model is None
    assert settings.model_aliases == {}
