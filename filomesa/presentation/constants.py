"""Presentation layer constants."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Final

from filomesa.infrastructure.project_info import ProjectInfo


class EnvVar(StrEnum):
    """Environment variable names."""

    DATABASE_URL = "FILOMESA_DATABASE_URL"
    DEV_COMPOSE_DB_HOST = "FILOMESA_DEV_COMPOSE_DB_HOST"
    DEV_FRONTEND_PORTS = "FILOMESA_DEV_FRONTEND_PORTS"
    CLI_API_KEY = "FILOMESA_CLI_API_KEY"
    DEV_HOSTS = "FILOMESA_DEV_HOSTS"
    WORKFLOW_PRESETS_DIR = "FILOMESA_WORKFLOW_PRESETS_DIR"
    CUTOVER_EPOCH_TOKEN = "FILOMESA_CUTOVER_EPOCH_TOKEN"
    RUNTIME_WRITE_EPOCH_TOKEN = "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN"


class APIRoute(StrEnum):
    """API route paths for @router decorators."""

    # Admin routes
    ADMIN_USERS = "/users"
    ADMIN_VERSION_INFO = "/version-info"
    ADMIN_USER_BY_ID = "/users/{user_id}"
    ADMIN_USER_PASSWORD = "/users/{user_id}/password"
    ADMIN_SETTINGS = "/settings"
    ADMIN_SETTINGS_LLM_PROVIDER = "/settings/llm/provider"
    ADMIN_SETTINGS_MEDIA = "/settings/media"
    ADMIN_SETTINGS_EXPORT = "/settings/export"
    ADMIN_SETTINGS_MEDIA_CLEANUP = "/settings/media/cleanup"
    ADMIN_SETTINGS_MAINTENANCE = "/settings/maintenance"
    ADMIN_SETTINGS_CHAT_STREAMING = "/settings/chat/streaming"
    ADMIN_SETTINGS_MODEL_SELECTOR = "/settings/model/selector"
    ADMIN_SETTINGS_LLM_CATALOG = "/settings/llm/catalog"
    ADMIN_SETTINGS_LLM_CATALOG_STATUS = "/settings/llm/catalog/status"
    ADMIN_SETTINGS_LLM_CATALOG_REFRESH = "/settings/llm/catalog/refresh"
    ADMIN_SETTINGS_INTERNAL = "/settings/internal/full"
    ADMIN_MEDIA_ASSETS = "/media/assets"
    ADMIN_MEDIA_ASSETS_DELETE = "/media/assets/deletions"
    ADMIN_MEDIA_ASSETS_RETRY_DELETING = "/media/assets/deletions/retry"
    ADMIN_MEDIA_ORPHANS = "/media/orphans"
    ADMIN_MEDIA_ORPHANS_DELETE = "/media/orphans/deletions"
    ADMIN_MEDIA_SCAN_RUNS = "/media/scan/runs"
    ADMIN_MEDIA_SCAN_RUN_BY_ID = "/media/scan/runs/{scan_run_id}"

    # Auth routes
    AUTH_LOGIN = "/login"
    AUTH_LOGOUT = "/logout"
    AUTH_LOGOUT_ALL = "/sessions"
    AUTH_SESSIONS = "/sessions"
    AUTH_SESSION_BY_ID = "/sessions/{auth_session_id}"
    AUTH_REFRESH = "/refresh"
    AUTH_CSRF = "/csrf"
    AUTH_API_KEYS = "/keys"
    AUTH_API_KEY_BY_ID = "/keys/{api_key_id}"
    AUTH_API_KEYS_ALL = "/admin/keys"
    AUTH_API_KEYS_SCOPES = "/keys/scopes"

    # Authenticated user self-service routes
    USER_ME = "/me"
    USER_ME_PASSWORD = "/me/password"

    # User setting routes
    USER_SETTINGS = "/settings"
    USER_SETTINGS_EXPORT = "/settings/export"
    USER_SETTINGS_DISPLAY = "/settings/display"
    USER_SETTINGS_CHAT = "/settings/chat"
    USER_SETTINGS_ATTACHMENTS = "/settings/attachments"
    USER_SETTINGS_MEDIA_CLEANUP = "/settings/media/cleanup"
    USER_SETTINGS_NOTIFICATIONS = "/settings/notifications"
    USER_SETTINGS_MODEL_RUNTIME = "/settings/model/runtime"

    # Chat routes
    USER_WORKFLOWS = "/workflows"
    USER_WORKFLOW_BY_ID = "/workflows/{workflow_id}"
    USER_WORKFLOW_ENABLED = "/workflows/{workflow_id}/enabled"
    USER_WORKFLOW_EXECUTIONS = "/workflows/executions"
    CHAT_MODELS = "/models"
    CHAT_MODELS_CATALOG = "/models/catalog"
    CHAT_MODELS_USER_METADATA = "/users/me/models/metadata"
    CHAT_MODELS_ANNOTATION_COPY = "/models/annotations/copy"
    CHAT_MODELS_RUNNING_STREAM = "/models/running/stream"
    CHAT_MODELS_LOAD = "/models/load"
    CHAT_MODELS_UNLOAD = "/models/unload"
    CHAT_COMPLETIONS = "/chat/completions"
    SYSTEM_ONE = "/systemone"
    CHAT_SESSIONS = "/sessions"
    CHAT_SESSIONS_SEARCH = "/sessions/search"
    CHAT_SESSIONS_IMPORT = "/sessions/import"
    CHAT_SESSIONS_EXPORT_ZIP = "/sessions/export/zip"
    EXPORT_JOBS = "/exports"
    EXPORT_JOB_BY_ID = "/exports/{job_id}"
    EXPORT_JOB_CANCEL = "/exports/{job_id}/cancel"
    EXPORT_JOB_DOWNLOAD = "/exports/{job_id}/download"
    CHAT_SESSIONS_EXPORT_TEMP = "/sessions/export/temp"
    CHAT_SESSIONS_IMPORT_ZIP = "/sessions/import/zip"
    CHAT_SESSION_BY_ID = "/sessions/{session_id}"
    CHAT_SESSION_EXPORT = "/sessions/{session_id}/export"
    CHAT_SESSION_EXPORT_ZIP = "/sessions/{session_id}/export/zip"
    CHAT_SESSION_METADATA = "/sessions/{session_id}/metadata"
    CHAT_SESSION_SEARCH = "/sessions/{session_id}/search"
    CHAT_SESSION_STATISTICS = "/sessions/{session_id}/statistics"
    CHAT_SESSION_MESSAGES = "/sessions/{session_id}/messages"
    CHAT_MESSAGE_BY_ID = "/sessions/{session_id}/messages/{message_id}"
    CHAT_BRANCH_DELETE = "/sessions/{session_id}/messages/branches"
    CHAT_MESSAGE_CONTINUE = "/sessions/{session_id}/messages/{message_id}/continue"
    CHAT_MESSAGE_STOP = "/sessions/{session_id}/messages/{message_id}/stop"

    # Workflow preset routes
    WORKFLOW_PRESETS = "/workflows/presets"
    WORKFLOW_PRESET_IMPORT = "/workflows/presets/{preset_id:path}/import"
    WORKFLOW_PRESET_UPDATE = "/workflows/presets/update"

    # Provider routes
    PROVIDERS = "/providers"
    PROVIDER_BY_ID = "/providers/{provider_id}"
    PROVIDER_STATUS = "/providers/{provider_id}/status"
    PROVIDER_LLAMA_SWAP_CONFIG = "/providers/{provider_id}/config"
    PROVIDER_MODEL_TEST = "/providers/tests"

    # Model lease routes
    MODEL_LEASES = "/models/leases"
    MODEL_LEASE_RENEW = "/models/leases/{lease_id}"
    MODEL_LEASE_BY_ID = "/models/leases/{lease_id}"
    MODEL_LEASE_RELEASE_ALL = "/models/leases"
    MODEL_LEASE_PROVIDER_FAILURES = "/models/leases/providers/failures"

    # Media routes
    MEDIA_UPLOADS = "/uploads"
    MEDIA_CONTENT = "/assets/{media_asset_id}/content"
    MEDIA_REFERENCES = "/assets/{media_asset_id}/references"
    MEDIA_LIST = ""
    MEDIA_DELETE = "/deletions"
    MEDIA_PENDING_DELETE = "/pending/deletions"
    MEDIA_CLEANUP = "/cleanup"

    # Status routes
    STATUS = "/status"

    # Health routes
    HEALTH = "/health"
    READY = "/ready"


class OAuthTokenURL(StrEnum):
    """OAuth2 token URLs."""

    AUTH_LOGIN = "/auth/login"


class AuthCookieName(StrEnum):
    """Logical authentication cookie names.

    The name a browser stores comes from `auth_cookie_name`, which prefixes it when the cookie is `Secure`.
    """

    SESSION = "filomesa_session"
    REFRESH_TOKEN = "filomesa_refresh_token"
    CSRF_TOKEN = "filomesa_csrf_token"


SECURE_AUTH_COOKIE_PREFIX = "__Secure-"


def auth_cookie_name(name: AuthCookieName, *, secure: bool) -> str:
    """Return the cookie name stored by the browser for the configured `Secure` attribute.

    `Secure` cookies get the `__Secure-` prefix so a `Secure` cookie issued by an HTTPS deployment on the same
    hostname cannot occupy the name of a cookie an HTTP deployment needs to store. `__Host-` is not usable because
    the refresh cookie is scoped to its own path.
    """
    return f"{SECURE_AUTH_COOKIE_PREFIX}{name.value}" if secure else name.value


class AuthHeaderName(StrEnum):
    """Authentication header names."""

    CSRF_TOKEN = "X-CSRF-Token"


class APITag(StrEnum):
    """API tags for router grouping in OpenAPI documentation."""

    ADMIN = "admin"
    API_KEY_MANAGEMENT = "api-key-management"
    AUTHENTICATION = "authentication"
    CHAT = "chat"
    MEDIA = "media"
    MODEL_LEASE = "model-lease"
    SESSION = "session"
    STATUS = "status"
    HEALTH = "health"
    WORKFLOW = "workflow"


class APIPrefix(StrEnum):
    """API path prefixes for routing."""

    AUTH = "/auth"
    API = "/api"


MEDIA_API_PREFIX: Final[str] = f"{APIPrefix.API}/media"


class APIEndpoint(StrEnum):
    """Exact API endpoint paths."""

    FAVICON = "/favicon.ico"
    ROBOTS = "/robots.txt"
    MANIFEST = "/manifest.json"
    OPENAPI = "/openapi.json"
    DOCS = "/docs"
    REDOC = "/redoc"


class ChatExportFilenamePrecision(StrEnum):
    """Supported precision for chat export ZIP filenames."""

    SECOND = "second"


CHAT_EXPORT_FILENAME_PREFIX: Final[str] = "chat-export-"
CHAT_EXPORT_FILENAME_DATE_SEPARATOR: Final[str] = "-"
CHAT_EXPORT_FILENAME_DATETIME_SEPARATOR: Final[str] = "T"
CHAT_EXPORT_FILENAME_TIME_SEPARATOR: Final[str] = "-"
CHAT_EXPORT_FILENAME_PRECISION: Final[ChatExportFilenamePrecision] = ChatExportFilenamePrecision.SECOND
CHAT_EXPORT_FILENAME_SUFFIX: Final[str] = ".zip"


def _build_chat_export_filename(now: datetime | None = None) -> str:  # pyright: ignore[reportUnusedFunction]  # Shared by chat export endpoint callers.
    """Build the UTC second-precision filename for a chat export ZIP."""
    timestamp = now if now is not None else datetime.now(UTC)
    return (
        f"{CHAT_EXPORT_FILENAME_PREFIX}{timestamp:%Y}{CHAT_EXPORT_FILENAME_DATE_SEPARATOR}{timestamp:%m}"
        f"{CHAT_EXPORT_FILENAME_DATE_SEPARATOR}{timestamp:%d}{CHAT_EXPORT_FILENAME_DATETIME_SEPARATOR}"
        f"{timestamp:%H}{CHAT_EXPORT_FILENAME_TIME_SEPARATOR}{timestamp:%M}{CHAT_EXPORT_FILENAME_TIME_SEPARATOR}"
        f"{timestamp:%S}{CHAT_EXPORT_FILENAME_SUFFIX}"
    )


# Application information
_project_info = ProjectInfo.load_from_pyproject()
APP_TITLE: Final[str] = _project_info.title
APP_DESCRIPTION: Final[str] = _project_info.description
APP_VERSION: Final[str] = _project_info.version

# File paths
DIST_DIR_NAME: Final[str] = "dist"
INDEX_HTML: Final[str] = "index.html"
MANIFEST_JSON: Final[str] = "manifest.json"
