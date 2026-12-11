from typing import Final


class UserSettings:
    """User-related settings and limits."""

    MIN_USERNAME_LENGTH: Final[int] = 3
    MAX_USERNAME_LENGTH: Final[int] = 50
    MIN_PASSWORD_LENGTH: Final[int] = 8
    MAX_PASSWORD_LENGTH: Final[int] = 128
    MAX_USERS_PER_PAGE: Final[int] = 1000
    DEFAULT_USERS_PER_PAGE: Final[int] = 100


class ApiKeySettings:
    """API Key-related settings and limits."""

    MIN_NAME_LENGTH: Final[int] = 1
    MAX_NAME_LENGTH: Final[int] = 100
    MAX_KEYS_PER_USER: Final[int] = 10
    MAX_KEYS_PER_PAGE: Final[int] = 1000
    DEFAULT_KEYS_PER_PAGE: Final[int] = 100
    KEY_LENGTH: Final[int] = 32
    MIN_KEY_LENGTH: Final[int] = 16
    MAX_KEY_LENGTH: Final[int] = 128


class PaginationSettings:
    """Pagination-related settings and limits."""

    MAX_LIMIT: Final[int] = 1000
    DEFAULT_LIMIT: Final[int] = 100
    MIN_OFFSET: Final[int] = 0
    DEFAULT_PAGE_SIZE: Final[int] = 50
    DEFAULT_CHAT_SESSION_PAGE_LIMIT: Final[int] = 10
    DEFAULT_WORKFLOW_EXECUTION_LOG_LIMIT: Final[int] = 20
    DEFAULT_RUNTIME_HISTORY_LIMIT: Final[int] = 200


class ProviderSeedSettings:
    """Provider request seed bounds."""

    MAX_UINT32_SEED: Final[int] = 2**32 - 1


class ChatHistorySettings:
    """Stable limits for history exploration payloads."""

    PREVIEW_CODEPOINT_LIMIT: Final[int] = 160


class DatabaseSettings:
    """Database field length settings."""

    USERNAME_LENGTH: Final[int] = 50
    EMAIL_LENGTH: Final[int] = 255
    HASHED_PASSWORD_LENGTH: Final[int] = 255
    API_KEY_NAME_LENGTH: Final[int] = 100


class ChatTitleValidationSettings:
    """Chat title validation constraint settings."""

    MIN_LENGTH: Final[int] = 1
    MAX_LENGTH: Final[int] = 500


class SecuritySettings:
    """Security-related settings."""

    GENERATED_PASSWORD_LENGTH: Final[int] = 12
    ACCESS_SESSION_EXPIRE_SECONDS: Final[int] = 60 * 60
    REFRESH_TOKEN_EXPIRE_SECONDS: Final[int] = 60 * 60 * 24 * 30
    REFRESH_TOKEN_REUSE_GRACE_SECONDS: Final[int] = 30


class LoginAdmissionSettings:
    """Local password-login failure scheduling policy."""

    FAILURE_RETENTION_SECONDS: Final[int] = 15 * 60
    MAX_TRACKED_NAMES: Final[int] = 10_000
    ZERO_DELAY_FAILURES: Final[int] = 5
    EXPONENTIAL_BACKOFF_LAST_FAILURE: Final[int] = 15
    MAX_BACKOFF_SECONDS: Final[int] = 900


class SecretTokenSettings:
    """Purpose-specific entropy sizes for generated one-time secret material."""

    CSRF_TOKEN_ENTROPY_BYTES: Final[int] = 32
    SESSION_TOKEN_ENTROPY_BYTES: Final[int] = 32
    BOOTSTRAP_SECRET_ENTROPY_BYTES: Final[int] = 32
    SECRET_BUNDLE_TOKEN_ENTROPY_BYTES: Final[int] = 32
    DUMMY_PASSWORD_HASH_ENTROPY_BYTES: Final[int] = 32


class GatewayTimeoutSettings:
    """Timeout defaults for application gateway probes."""

    PHASE_GATEWAY_REQUEST_TIMEOUT_SECONDS: Final[float] = 10.0


class PasswordValidationSettings:
    """Password validation constraint settings."""

    SPECIAL_CHARS: Final[str] = '!@#$%^&*(),.?":{}|<>'
    COMPLEXITY_PATTERN: Final[str] = (
        rf"^(?=[\x20-\x7E]{{{UserSettings.MIN_PASSWORD_LENGTH},{UserSettings.MAX_PASSWORD_LENGTH}}}$)"
        rf"(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[{SPECIAL_CHARS}])"
        rf"[\x20-\x7E]{{{UserSettings.MIN_PASSWORD_LENGTH},{UserSettings.MAX_PASSWORD_LENGTH}}}$"
    )
    MIN_SPECIAL_CHARS: Final[int] = 1
    MIN_UPPERCASE: Final[int] = 1
    MIN_LOWERCASE: Final[int] = 1
    MIN_DIGITS: Final[int] = 1


class UsernameValidationSettings:
    """Username validation constraint settings."""

    ALLOWED_SPECIAL_CHARS: Final[str] = "_-"
    FORBIDDEN_START_END_CHARS: Final[str] = "_-"


class ApiKeyValidationSettings:
    """API key validation constraint settings."""

    ALLOWED_CHARS: Final[str] = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"


class ApiKeyValidationMessages:
    """API key validation error messages."""

    REQUIRED: Final[str] = "API key is required."
    TYPE_MISMATCH: Final[str] = "API key must be a string."
    EMPTY: Final[str] = "API key cannot be empty."
    TOO_SHORT: Final[str] = f"API key must be at least {ApiKeySettings.MIN_KEY_LENGTH} characters long."
    TOO_LONG: Final[str] = f"API key must not exceed {ApiKeySettings.MAX_KEY_LENGTH} characters."
    INVALID_CHARACTERS: Final[str] = (
        "API key contains invalid characters. Only alphanumeric characters, hyphens, and underscores are allowed."
    )


class ApiKeyNameValidationMessages:
    """API key name validation error messages."""

    REQUIRED: Final[str] = "API key name is required and cannot be empty."
    TYPE_MISMATCH: Final[str] = "API key name must be a string."
    TOO_SHORT: Final[str] = f"API key name must be at least {ApiKeySettings.MIN_NAME_LENGTH} characters."
    TOO_LONG: Final[str] = f"API key name must not exceed {ApiKeySettings.MAX_NAME_LENGTH} characters."


class HashedApiKeyValidationMessages:
    """Hashed API key validation error messages."""

    TYPE_MISMATCH: Final[str] = "Hashed API key must be a string."
    EMPTY: Final[str] = "Hashed API key cannot be empty."


class UserSettingDefaults:
    """User setting defaults and limits."""

    MIN_TITLE_GENERATION_CONTEXT_MAX_CHARS: Final[int] = 1000
    MAX_TITLE_GENERATION_CONTEXT_MAX_CHARS: Final[int] = 12000
    DEFAULT_TITLE_GENERATION_CONTEXT_MAX_CHARS: Final[int] = 3000
    MIN_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS: Final[int] = 1
    MAX_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS: Final[int] = 4000
    DEFAULT_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS: Final[int] = 2000
    DEFAULT_LONG_TEXT_PASTE_AUTO_ATTACH_THRESHOLD_BYTES: Final[int] = 3072
    MIN_NOTIFICATION_HISTORY_MAX_ITEMS: Final[int] = 10
    MAX_NOTIFICATION_HISTORY_MAX_ITEMS: Final[int] = 200
    DEFAULT_NOTIFICATION_HISTORY_MAX_ITEMS: Final[int] = 50


class ExportSettingsDefaults:
    """Default values for chat export configuration."""

    ZIP_MAX_SESSIONS: Final[int] = 30
    ZIP_MAX_MEDIA_TOTAL_BYTES: Final[int] = 500 * 1024 * 1024
    ZIP_IMPORT_MAX_ARCHIVE_BYTES: Final[int] = 100 * 1024 * 1024
    ZIP_IMPORT_MAX_UNCOMPRESSED_BYTES: Final[int] = 500 * 1024 * 1024
    ZIP_IMPORT_MAX_MEMBERS: Final[int] = 1000
    EXPORT_JOB_RETENTION_SECONDS: Final[int] = 86400
    EXPORT_JOB_MAX_ARCHIVE_BYTES: Final[int] = 2 * 1024 * 1024 * 1024
    EXPORT_ARCHIVE_CLEANUP_BATCH_SIZE: Final[int] = 200


class MediaSettingsDefaults:
    """Default values for media configuration."""

    CLIENT_IMAGE_RESIZE_MAX_SIDE_PX: Final[int] = 2048
    CLIENT_IMAGE_RESIZE_MAX_BYTES: Final[int] = 2 * 1024 * 1024
    CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO: Final[float] = 0.85
    SMALL_IMAGE_QUALITY_THRESHOLD_BYTES: Final[int] = 153_600
    SMALL_IMAGE_QUALITY: Final[int] = 95
    MESSAGE_TEXT_MAX_BYTES: Final[int] = 1024 * 1024
    PENDING_RETENTION_SECONDS: Final[int] = 24 * 60 * 60
    ORPHAN_GRACE_SECONDS: Final[int] = 24 * 60 * 60
    MAINTENANCE_PAGE_LIMIT: Final[int] = 100
    TEMPORARY_ASSET_CLEANUP_BATCH_SIZE: Final[int] = 200
    USER_MEDIA_PAGE_LIMIT: Final[int] = 50
    MAX_USER_MEDIA_PAGE_LIMIT: Final[int] = 100
    MAX_PENDING_DELETE_KEYS: Final[int] = 100
    MAX_PENDING_DELETE_BODY_BYTES: Final[int] = 64 * 1024
    ADMIN_MEDIA_LIST_LIMIT: Final[int] = 50
    DEFAULT_UPLOAD_EXPIRATION_HOURS: Final[int] = 24
    MAX_ADMIN_MEDIA_LIST_LIMIT: Final[int] = 100
    MAX_ADMIN_MEDIA_OPERATION_ITEMS: Final[int] = 100
    ORPHAN_SCAN_MAX_PAGES: Final[int] = 5
    MAINTENANCE_WARNING_THRESHOLD: Final[int] = 10


class SystemConfigDefaults:
    """Default values for system configuration."""

    CORS_CREDENTIALS: Final[bool] = True

    SECURITY_X_CONTENT_TYPE_OPTIONS: Final[str] = "nosniff"
    SECURITY_REFERRER_POLICY: Final[str] = "strict-origin-when-cross-origin"
    SECURITY_CONTENT_SECURITY_POLICY: Final[str] = (
        "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
        "style-src 'self'; style-src-elem 'self' 'unsafe-inline'; "
        "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
    )
    # Default shipped with a fixed sha256 allowlist for style elements. Libraries such as CodeMirror inject
    # style elements whose content depends on the mounted extensions, so a fixed allowlist blocked them in
    # production. Provisioning stored it verbatim, so an exact match is an untouched default snapshot.
    HASH_ALLOWLIST_SECURITY_CONTENT_SECURITY_POLICY: Final[str] = (
        "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
        "style-src 'self' 'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=' "
        "'sha256-uWIMwNTspGW/nIfJQUa+Ri4RNytuMmMXgRM9lALX8T0=' "
        "'sha256-StEaX+se6YS7pqjzrzMIA0KaX9zF/8zAhvQXZAe5epY=' "
        "'sha256-nzTgYzXYDNe6BAHiiI7NNlfK8n/auuOAhh2t92YvuXo=' "
        "'sha256-vGQdhYJbTuF+M8iCn1IZCHpdkiICocWHDq4qnQF4Rjw='; "
        "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
    )
    # Runtime value used for databases that still contain the earlier shipped default below.
    # Keep this stable when the default for new deployments changes.
    PREVIOUS_EFFECTIVE_SECURITY_CONTENT_SECURITY_POLICY: Final[str] = (
        "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' https: data:"
    )
    # Default shipped before img-src was restricted. Provisioning stored it verbatim, so an exact match is an
    # untouched default snapshot rather than an operator customization.
    PREVIOUS_SECURITY_CONTENT_SECURITY_POLICY: Final[str] = (
        "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
        "font-src 'self' https: data:"
    )

    # LLM Provider settings (unified provider configuration)
    LLM_PROVIDER_TYPE: Final[str] = "openai_compatible"
    LLM_PROVIDER_BASE_URL: Final[str] = "http://localhost:9090/v1"
    LLM_PROVIDER_API_KEY: Final[str | None] = None
    LLM_PROVIDER_TIMEOUT: Final[int] = 60
    LLM_PROVIDER_MODEL_MANAGEMENT_URL: Final[str] = "http://localhost:9090"
    LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT: Final[int] = 60
    LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT: Final[int] = 30
    LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT: Final[int] = 120
    CHAT_STREAMING_ABORT_PERSIST_TIMEOUT: Final[int] = 5

    LOGGING_LEVEL: Final[str] = "INFO"
    LOGGING_FORMAT: Final[str] = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    LITELLM_CATALOG_FETCH_URL: Final[str] = (
        "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
    )
    LITELLM_CATALOG_TTL_SECONDS: Final[int] = 6 * 60 * 60


class ContainerBootstrapLLMProviderDefaults:
    """Default LLM provider URLs used by container-oriented database bootstrap."""

    BASE_URL: Final[str] = "http://host.containers.internal:9090/v1"
    MODEL_MANAGEMENT_URL: Final[str] = "http://host.containers.internal:9090"
