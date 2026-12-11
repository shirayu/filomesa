"""Tests for scripts.generate.api_contracts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

from filomesa.domain.constants import (
    ChatTitleValidationSettings,
    PasswordValidationSettings,
    SecuritySettings,
    UserSettingDefaults,
    UserSettings,
)
from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS
from filomesa.domain.errors.codes import ErrorCategory
from filomesa.domain.value_objects.provider_preset import PROVIDER_PRESETS
from filomesa.domain.value_objects.user_setting_enums import SessionOpenScrollPosition
from filomesa.presentation.constants import AuthHeaderName
from scripts.generate.api_contracts.generate_api_contracts import main
from scripts.generate.api_contracts.renderers import _render_enum_object, render_file


class TestRenderEnumObject:
    def test_renders_const_block(self) -> None:
        from enum import StrEnum

        class MyEnum(StrEnum):
            FOO = "foo_val"
            BAR = "bar_val"

        lines = _render_enum_object("MY_OBJ", "MyType", MyEnum)
        joined = "\n".join(lines)
        assert "export const MY_OBJ = {" in joined
        assert 'FOO: "foo_val",' in joined
        assert 'BAR: "bar_val",' in joined
        assert '} as const satisfies Record<string, import("./types.gen").MyType>;' in joined
        assert "export type MyType = (typeof MY_OBJ)[keyof typeof MY_OBJ];" in joined

    def test_skips_private_members(self) -> None:
        from enum import StrEnum

        class MyEnum(StrEnum):
            PUBLIC = "pub"
            _PRIVATE = "priv"

        lines = _render_enum_object("OBJ", "T", MyEnum)
        joined = "\n".join(lines)
        assert "_PRIVATE" not in joined
        assert "PUBLIC" in joined


class TestRenderFile:
    def test_contains_auto_generated_comment(self) -> None:
        content = render_file()
        assert "auto-generated" in content

    def test_imports_types(self) -> None:
        content = render_file()
        assert "UserSettingResponse" in content
        assert "trustedByteSize" in content
        assert "type ByteSize" in content
        assert "type MessageId" in content
        assert "type SessionId" in content
        assert "type SessionRevision" in content
        assert '} from "../semantic-types.gen";' in content

    def test_contains_validation_and_server_error_codes(self) -> None:
        content = render_file()
        assert "VALIDATION_ERROR_CODE" in content
        assert "SERVER_ERROR_CODE" in content
        assert "USER_ROLE" in content
        assert "USER_ROLE_VALUES = Object.values(USER_ROLE) as readonly UserRole[]" in content
        assert "MESSAGE_ROLE" in content
        assert "MESSAGE_ROLE_VALUES = Object.values(MESSAGE_ROLE) as readonly MessageRole[]" in content
        assert "HISTORY_MESSAGE_SELECTION" in content
        assert 'COMPLETED_USER_ASSISTANT_PAIRS: "completed_user_assistant_pairs"' in content
        assert "CONTENT_PART_TYPE" in content
        assert "SESSION_OPEN_SCROLL_POSITION" in content
        assert (
            "SESSION_OPEN_SCROLL_POSITION_VALUES = Object.values(SESSION_OPEN_SCROLL_POSITION) "
            "as readonly SessionOpenScrollPosition[]"
        ) in content
        assert "TEMPORARY_EXPIRE_PART_TYPES = [CONTENT_PART_TYPE.IMAGE]" in content

    def test_contains_chat_export_filename_contract(self) -> None:
        expected = """export const CHAT_EXPORT_FILENAME_CONTRACT = {
  prefix: "chat-export-",
  dateSeparator: "-",
  dateTimeSeparator: "T",
  timeSeparator: "-",
  precision: "second",
  suffix: ".zip",
} as const;
export type ChatExportFilenameContract = typeof CHAT_EXPORT_FILENAME_CONTRACT;
"""

        assert expected in render_file()

    def test_contains_durable_runtime_contract(self) -> None:
        content = render_file()
        assert "RUNTIME_CONTRACT_VERSION = 1 as const" in content
        assert 'RUNTIME_CONTRACT_VERSION_HEADER = "X-Runtime-Contract-Version"' in content
        assert 'STREAM_STOP: "stream-stop"' in content
        assert 'EDIT_SUBMIT: "edit-submit"' in content
        assert 'kind: "upgrade-required"; expected_version: RuntimeContractVersion' in content
        assert 'kind: "transient-exhausted"; attempts: 5' in content

    def test_error_code_blocks_do_not_include_category_values(self) -> None:
        content = render_file()
        error_code_content = content.split("export const LLM_ERROR_CATEGORY_FALLBACK_CODE", maxsplit=1)[0]
        for category in ErrorCategory:
            assert f': "{category.value}",' not in error_code_content

    def test_contains_generated_defaults_and_provider_presets(self) -> None:
        content = render_file()
        assert "USER_SETTING_DEFAULTS" in content
        assert '"composer_text_draft_persistence_enabled": true' in content
        assert (
            f'"auto_multiple_title_generation_max_tokens": '
            f"{UserSettingDefaults.DEFAULT_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS}"
        ) in content
        assert '"session_open_scroll_position": "top"' in content
        for position in SessionOpenScrollPosition:
            assert f'{position.name}: "{position.value}",' in content
        assert "message_text_max_bytes: trustedByteSize(1048576)" in content
        assert (
            '"long_text_paste_auto_attach_threshold_bytes": '
            f"trustedByteSize({UserSettingDefaults.DEFAULT_LONG_TEXT_PASTE_AUTO_ATTACH_THRESHOLD_BYTES})"
        ) in content
        assert f"CHAT_TITLE_MAX_LENGTH = {ChatTitleValidationSettings.MAX_LENGTH} as const" in content
        assert "PASSWORD_REQUIREMENTS_CONTRACT" in content
        assert f"minLength: {UserSettings.MIN_PASSWORD_LENGTH}" in content
        assert f"maxLength: {UserSettings.MAX_PASSWORD_LENGTH}" in content
        assert f"minSpecialChars: {PasswordValidationSettings.MIN_SPECIAL_CHARS}" in content
        assert f"specialChars: {json.dumps(PasswordValidationSettings.SPECIAL_CHARS)}" in content
        reserved_ids = ", ".join(f'"{provider_id}"' for provider_id in sorted(RESERVED_PROVIDER_IDS))
        assert f"RESERVED_PROVIDER_IDS: readonly string[] = [{reserved_ids}]" in content
        assert "PROVIDER_TYPE_VALUES = Object.values(PROVIDER_TYPE) as readonly ProviderType[]" in content
        assert "timeout_seconds: trustedDurationSeconds(60)" in content
        assert 'timeout_seconds: import("../semantic-types.gen").DurationSeconds' in content
        assert ("export const IMAGE_QUALITY_CONSTRAINTS = {\n  min: 1,\n  max: 100,\n} as const;") in content
        assert (
            "export const PROVIDER_REQUEST_CONSTRAINTS = {\n"
            "  name: { minLength: 1, maxLength: 128 },\n"
            "  timeout_seconds: { min: trustedDurationSeconds(1), max: trustedDurationSeconds(600) },\n"
            "} satisfies ProviderRequestConstraintContract;"
        ) in content
        assert "export const ADMIN_MEDIA_LIST_DEFAULT_LIMIT = 50 as const;" in content
        assert 'export const LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION = "v278" as const;' in content
        for preset in PROVIDER_PRESETS:
            assert f'providerType: "{preset.provider_type.value}"' in content
            assert f'baseUrl: "{preset.base_url}"' in content
            assert f"timeout_seconds: trustedDurationSeconds({preset.timeout_seconds})" in content
        assert "AUTH_SETTINGS_DEFAULTS" in content
        assert f"accessSessionExpireSeconds: {SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS}" in content
        assert f"refreshTokenExpireSeconds: {SecuritySettings.REFRESH_TOKEN_EXPIRE_SECONDS}" in content
        assert "AUTH_CSRF_COOKIE_NAME" not in content  # cookie names depend on the server `Secure` setting
        assert f'AUTH_CSRF_HEADER_NAME = "{AuthHeaderName.CSRF_TOKEN.value}"' in content
        assert "export type AuthCsrfHeaderName = typeof AUTH_CSRF_HEADER_NAME" in content

    def test_ends_with_newline(self) -> None:
        content = render_file()
        assert content.endswith("\n")


class TestMain:
    def test_writes_output_file(self, tmp_path: Path) -> None:
        output = tmp_path / "out" / "api_contracts.ts"
        with patch.object(sys, "argv", ["generate_api_contracts.py", "--output", str(output)]):
            result = main()
        assert result == 0
        assert output.exists()
        content = output.read_text(encoding="utf-8")
        assert "auto-generated" in content

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        output = tmp_path / "deep" / "nested" / "dir" / "contracts.ts"
        with patch.object(sys, "argv", ["generate_api_contracts.py", "--output", str(output)]):
            result = main()
        assert result == 0
        assert output.exists()
