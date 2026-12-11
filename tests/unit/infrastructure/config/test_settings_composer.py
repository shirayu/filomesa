"""Tests for explicit runtime settings composition."""

from pathlib import Path

import pytest
from pydantic import SecretStr

from filomesa.domain.value_objects.system_config import (
    AuthSettings as SystemAuthSettings,
)
from filomesa.domain.value_objects.system_config import (
    ChatStreamingSettings as SystemChatStreamingSettings,
)
from filomesa.domain.value_objects.system_config import (
    ClientImageResizePolicy,
    CookieSameSite,
    MediaSettings,
    SystemConfig,
)
from filomesa.domain.value_objects.system_config import (
    CorsSettings as SystemCorsSettings,
)
from filomesa.domain.value_objects.system_config import (
    LLMProviderSettings as SystemLLMProviderSettings,
)
from filomesa.domain.value_objects.system_config import (
    LoggingSettings as SystemLoggingSettings,
)
from filomesa.domain.value_objects.system_config import (
    SecurityHeaderSettings as SystemSecurityHeaderSettings,
)
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_models import (
    EnvironmentApiSettings,
    EnvironmentAuthSettings,
    EnvironmentMaintenanceSettings,
    EnvironmentRuntimeWriteSettings,
    EnvironmentSecurityHeaderSettings,
)
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.settings_composer import SettingsComposer


def _make_environment(*, allow_insecure_media_http: bool | None, hsts_enabled: bool = False) -> EnvironmentSettings:
    return EnvironmentSettings(
        api=EnvironmentApiSettings(host="environment-host", port=4321),
        auth=EnvironmentAuthSettings(
            cookie_secure=False,
            cookie_same_site=CookieSameSite.STRICT,
            refresh_token_expire_seconds=86_400,
            refresh_token_hash_pepper=SecretStr("environment-pepper-0000000000000"),
            auth_session_token_hash_pepper=SecretStr("environment-session-pepper-0000000"),
        ),
        security_headers=EnvironmentSecurityHeaderSettings(
            allow_insecure_media_http=allow_insecure_media_http,
            hsts_enabled=hsts_enabled,
        ),
        runtime_write=EnvironmentRuntimeWriteSettings(
            epoch_token=SecretStr("environment-runtime-token-0000000000000000000"),
        ),
        storage=EnvironmentStorageSettings(
            bucket="environment-media",
            endpoint_url=None,
            access_key_id=None,
            secret_access_key=None,
            region="environment-region",
            presigned_url_expires_seconds=1234,
        ),
        maintenance=EnvironmentMaintenanceSettings(
            enabled=False,
            shutdown_grace_seconds=25,
        ),
        workflow_presets_dir=Path("/environment/presets"),
    )


def _make_system_config() -> SystemConfig:
    return SystemConfig(
        cors=SystemCorsSettings(
            origins=["https://database.example"],
            credentials=False,
            methods=["GET", "POST"],
            headers=["Authorization"],
        ),
        auth=SystemAuthSettings(
            access_session_expire_seconds=654,
        ),
        security_headers=SystemSecurityHeaderSettings(
            x_content_type_options="database-content-type",
            referrer_policy="database-referrer",
            content_security_policy="database-csp",
        ),
        llm_provider=SystemLLMProviderSettings(
            provider_type="database-provider",
            base_url="https://database.example/v1",
            api_key=SecretStr("database-api-key"),
            timeout_seconds=41,
            model_management_url="https://database.example/models",
            stream_first_token_timeout_seconds=42,
            stream_inter_chunk_timeout_seconds=43,
        ),
        logging=SystemLoggingSettings(
            level="WARNING",
            format="database-format",
        ),
        chat_streaming=SystemChatStreamingSettings(abort_persist_timeout_seconds=7),
    )


def test_composes_every_setting_from_its_declared_owner() -> None:
    """Each final field is selected explicitly from DB, environment, or bootstrap."""
    settings = SettingsComposer().compose(
        system_config=_make_system_config(),
        environment=_make_environment(allow_insecure_media_http=False),
        bootstrap=DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database"),
    )

    assert settings.api.model_dump() == {"host": "environment-host", "port": 4321}
    assert settings.cors.model_dump() == {
        "origins": ["https://database.example"],
        "credentials": False,
        "methods": ["GET", "POST"],
        "headers": ["Authorization"],
    }
    assert settings.security_headers.model_dump() == {
        "x_content_type_options": "database-content-type",
        "referrer_policy": "database-referrer",
        "content_security_policy": "database-csp",
        "allow_insecure_media_http": False,
        "media_delivery_origin": "https://environment-media.s3.amazonaws.com",
        "hsts_enabled": False,
    }
    assert settings.llm_provider.provider_type == "database-provider"
    assert settings.llm_provider.base_url == "https://database.example/v1"
    assert settings.llm_provider.api_key == SecretStr("database-api-key")
    assert settings.llm_provider.timeout_seconds == 41
    assert settings.llm_provider.model_management_url == "https://database.example/models"
    assert settings.llm_provider.stream_first_token_timeout_seconds == 42.0
    assert settings.llm_provider.stream_inter_chunk_timeout_seconds == 43.0
    assert settings.logging.model_dump() == {"level": "WARNING", "format": "database-format"}
    assert settings.database.url == "postgresql+asyncpg://bootstrap/database"
    assert settings.auth.access_session_expire_seconds == 654
    assert settings.auth.refresh_token_expire_seconds == 86_400
    assert settings.auth.cookie_secure is False
    assert settings.auth.cookie_same_site == "strict"
    assert settings.auth.refresh_token_hash_pepper == SecretStr("environment-pepper-0000000000000")
    assert settings.auth.auth_session_token_hash_pepper == SecretStr("environment-session-pepper-0000000")
    assert settings.storage.bucket == "environment-media"
    assert settings.storage.region == "environment-region"
    assert settings.storage.presigned_url_expires_seconds == 1234
    assert settings.chat_streaming.abort_persist_timeout_seconds == 7
    assert settings.maintenance.enabled is False
    assert settings.maintenance.shutdown_grace_seconds == 25
    assert settings.maintenance.cleanup_old_sessions.interval_seconds == 3600
    assert settings.maintenance.cleanup_expired_pending_media.expired_pending_warning_threshold == 10
    assert settings.maintenance.cleanup_orphaned_media.orphaned_warning_threshold == 10
    assert settings.workflow_presets_dir == Path("/environment/presets")


def test_media_settings_composition_reflects_every_system_config_field() -> None:
    """SettingsComposer must forward every MediaSettings field from SystemConfig."""
    non_default_media = MediaSettings(
        client_image_resize_policy=ClientImageResizePolicy.DISABLED,
        client_image_resize_max_side_px=1234,
        client_image_resize_max_bytes=999_000,
        client_image_resize_avif_quality_ratio=0.72,
        small_image_quality_threshold_bytes=999_001,
        small_image_quality=42,
        message_text_max_bytes=999_003,
    )
    system_config = _make_system_config().model_copy(update={"media": non_default_media})

    settings = SettingsComposer().compose(
        system_config=system_config,
        environment=_make_environment(allow_insecure_media_http=False),
        bootstrap=DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database"),
    )

    assert settings.media.model_dump() == non_default_media.model_dump()


def test_derives_insecure_media_http_only_when_environment_value_is_unset() -> None:
    """The derived CSP setting follows cookie security unless explicitly set."""
    composer = SettingsComposer()
    system_config = _make_system_config()
    bootstrap = DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database")

    derived = composer.compose(
        system_config=system_config,
        environment=_make_environment(allow_insecure_media_http=None),
        bootstrap=bootstrap,
    )
    explicit = composer.compose(
        system_config=system_config,
        environment=_make_environment(allow_insecure_media_http=False),
        bootstrap=bootstrap,
    )

    assert derived.security_headers.allow_insecure_media_http is True
    assert explicit.security_headers.allow_insecure_media_http is False


# The default shipped before img-src was restricted; provisioning stored it verbatim in every database.
_PREVIOUS_DEFAULT_CSP = (
    "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
    "font-src 'self' https: data:"
)
_PREVIOUS_EFFECTIVE_CSP = (
    "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' https: data:"
)


def _composed_csp(stored_csp: str) -> str:
    system_config = _make_system_config()
    system_config.security_headers.content_security_policy = stored_csp
    settings = SettingsComposer().compose(
        system_config=system_config,
        environment=_make_environment(allow_insecure_media_http=False),
        bootstrap=DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database"),
    )
    return settings.security_headers.content_security_policy


def test_stored_previous_default_csp_keeps_its_legacy_effective_policy() -> None:
    assert _composed_csp(_PREVIOUS_DEFAULT_CSP) == _PREVIOUS_EFFECTIVE_CSP


def test_stored_customized_csp_is_kept_even_when_it_widens_img_src() -> None:
    customized = _PREVIOUS_DEFAULT_CSP.replace("font-src", "connect-src 'self'; font-src")

    assert _composed_csp(customized) == customized


# The default shipped with a fixed sha256 allowlist for style elements; provisioning stored it verbatim.
_HASH_ALLOWLIST_DEFAULT_CSP = (
    "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
    "style-src 'self' 'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=' "
    "'sha256-uWIMwNTspGW/nIfJQUa+Ri4RNytuMmMXgRM9lALX8T0=' "
    "'sha256-StEaX+se6YS7pqjzrzMIA0KaX9zF/8zAhvQXZAe5epY=' "
    "'sha256-nzTgYzXYDNe6BAHiiI7NNlfK8n/auuOAhh2t92YvuXo=' "
    "'sha256-vGQdhYJbTuF+M8iCn1IZCHpdkiICocWHDq4qnQF4Rjw='; "
    "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
)
_HASH_ALLOWLIST_EFFECTIVE_CSP = (
    "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
    "style-src 'self'; style-src-elem 'self' 'unsafe-inline'; "
    "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
)


def test_stored_hash_allowlist_default_csp_gets_the_injected_style_element_policy() -> None:
    assert _composed_csp(_HASH_ALLOWLIST_DEFAULT_CSP) == _HASH_ALLOWLIST_EFFECTIVE_CSP


def test_stored_customized_hash_allowlist_csp_is_kept() -> None:
    customized = _HASH_ALLOWLIST_DEFAULT_CSP.replace("object-src 'none'", "object-src 'none'; connect-src 'self'")

    assert _composed_csp(customized) == customized


@pytest.mark.parametrize("hsts_enabled", [False, True])
def test_hsts_follows_only_its_own_environment_setting(hsts_enabled: bool) -> None:
    """HSTS is an explicit opt-in and is independent of cookie_secure (false in this environment)."""
    settings = SettingsComposer().compose(
        system_config=_make_system_config(),
        environment=_make_environment(allow_insecure_media_http=False, hsts_enabled=hsts_enabled),
        bootstrap=DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database"),
    )

    assert settings.security_headers.hsts_enabled is hsts_enabled


def test_hsts_stays_off_by_default_even_when_cookies_are_secure() -> None:
    """HTTPS operation alone must not make browsers remember the host name as HTTPS-only."""
    environment = _make_environment(allow_insecure_media_http=False)
    secure_auth = environment.auth.model_copy(update={"cookie_secure": True})
    settings = SettingsComposer().compose(
        system_config=_make_system_config(),
        environment=environment.model_copy(update={"auth": secure_auth}),
        bootstrap=DatabaseBootstrapSettings(database_url="postgresql+asyncpg://bootstrap/database"),
    )

    assert settings.auth.cookie_secure is True
    assert settings.security_headers.hsts_enabled is False
