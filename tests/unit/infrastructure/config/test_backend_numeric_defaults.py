"""Independent fixed-value coverage for named backend defaults."""

from filomesa.domain.constants import (
    GatewayTimeoutSettings,
    LoginAdmissionSettings,
    MediaSettingsDefaults,
    PaginationSettings,
    ProviderSeedSettings,
    SecretTokenSettings,
)
from filomesa.domain.value_objects.setup_claim import SETUP_CLAIM_TOKEN_LENGTH
from filomesa.domain.value_objects.workflow_definition_models import LATEST_WORKFLOW_SCHEMA_VERSION
from filomesa.infrastructure.config.chat_stream_defaults import COMPLETED_CHAT_STREAM_RESULT_TTL_SECONDS
from filomesa.infrastructure.config.database_defaults import DATABASE_PROBE_TIMEOUT_SECONDS, DATABASE_QUERY_CHUNK_SIZE
from filomesa.infrastructure.config.environment_models import (
    EnvironmentImageTransformerSettings,
    EnvironmentPasswordHasherSettings,
)
from filomesa.infrastructure.config.external_api_defaults import GITHUB_RELEASE_REQUEST_TIMEOUT_SECONDS
from filomesa.infrastructure.config.maintenance import DEFAULT_SHUTDOWN_GRACE_SECONDS
from filomesa.infrastructure.config.media_defaults import (
    DEFAULT_IMAGE_THUMBNAIL_QUALITY,
    DEFAULT_IMAGE_TRANSFORMER_QUALITY,
)
from filomesa.infrastructure.config.provider_defaults import (
    LITELLM_CATALOG_CONNECT_TIMEOUT_SECONDS,
    LITELLM_CATALOG_READ_TIMEOUT_SECONDS,
    LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS,
    LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_SECONDS,
    LLAMA_SWAP_VERSION_TIMEOUT_SECONDS,
    MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS,
    MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS,
    PROVIDER_MODEL_LIST_FAILURE_COOLDOWN_SECONDS,
    PROVIDER_MODEL_LIST_TTL_SECONDS,
    PROVIDER_STREAM_CLOSE_TIMEOUT_SECONDS,
)
from filomesa.infrastructure.config.storage_defaults import STORAGE_PROVISION_RETRY_INTERVAL_SECONDS
from filomesa.presentation.export_job_runner import (
    EXPORT_SESSION_FETCH_COUNT,
    ZIP_CENTRAL_DIRECTORY_HEADER_FIXED_LENGTH,
    ZIP_END_OF_CENTRAL_DIRECTORY_FIXED_LENGTH,
    ZIP_FILENAME_COPY_COUNT,
    ZIP_LOCAL_FILE_HEADER_FIXED_LENGTH,
)


def test_pagination_and_media_defaults_keep_their_existing_values() -> None:
    assert PaginationSettings.DEFAULT_PAGE_SIZE == 50
    assert PaginationSettings.DEFAULT_LIMIT == 100
    assert PaginationSettings.MAX_LIMIT == 1000
    assert PaginationSettings.DEFAULT_RUNTIME_HISTORY_LIMIT == 200
    assert MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS == 24


def test_runtime_and_provider_timeout_defaults_keep_their_existing_values() -> None:
    assert DEFAULT_SHUTDOWN_GRACE_SECONDS == 10
    assert DATABASE_PROBE_TIMEOUT_SECONDS == 3
    assert DATABASE_QUERY_CHUNK_SIZE == 500
    assert LITELLM_CATALOG_CONNECT_TIMEOUT_SECONDS == 2.0
    assert LITELLM_CATALOG_READ_TIMEOUT_SECONDS == 10.0
    assert LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_SECONDS == 120
    assert LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS == 10.0
    assert LLAMA_SWAP_VERSION_TIMEOUT_SECONDS == 10.0
    assert MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS == 60.0
    assert MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS == 3.0
    assert PROVIDER_MODEL_LIST_TTL_SECONDS == 30.0
    assert PROVIDER_MODEL_LIST_FAILURE_COOLDOWN_SECONDS == 5.0
    assert PROVIDER_STREAM_CLOSE_TIMEOUT_SECONDS == 5
    assert COMPLETED_CHAT_STREAM_RESULT_TTL_SECONDS == 60.0
    assert STORAGE_PROVISION_RETRY_INTERVAL_SECONDS == 2
    assert GITHUB_RELEASE_REQUEST_TIMEOUT_SECONDS == 3.0
    assert GatewayTimeoutSettings.PHASE_GATEWAY_REQUEST_TIMEOUT_SECONDS == 10.0


def test_bounded_offload_defaults_keep_their_independent_values() -> None:
    assert {
        field: EnvironmentImageTransformerSettings.model_fields[field].default
        for field in ("max_workers", "queue_limit", "acquire_timeout", "transform_timeout")
    } == {"max_workers": 2, "queue_limit": 8, "acquire_timeout": 5.0, "transform_timeout": 60.0}
    assert {
        field: EnvironmentPasswordHasherSettings.model_fields[field].default
        for field in ("max_workers", "queue_limit", "acquire_timeout", "call_timeout")
    } == {"max_workers": 2, "queue_limit": 8, "acquire_timeout": 5.0, "call_timeout": 10.0}


def test_media_quality_and_secret_token_defaults_keep_their_existing_values() -> None:
    assert DEFAULT_IMAGE_TRANSFORMER_QUALITY == 85
    assert DEFAULT_IMAGE_THUMBNAIL_QUALITY == 78
    assert SecretTokenSettings.CSRF_TOKEN_ENTROPY_BYTES == 32
    assert SecretTokenSettings.SESSION_TOKEN_ENTROPY_BYTES == 32
    assert SecretTokenSettings.BOOTSTRAP_SECRET_ENTROPY_BYTES == 32
    assert SecretTokenSettings.SECRET_BUNDLE_TOKEN_ENTROPY_BYTES == 32
    assert SecretTokenSettings.DUMMY_PASSWORD_HASH_ENTROPY_BYTES == 32


def test_numeric_protocol_limits_keep_their_existing_values() -> None:
    assert ProviderSeedSettings.MAX_UINT32_SEED == 4_294_967_295
    assert SETUP_CLAIM_TOKEN_LENGTH == 22
    assert LATEST_WORKFLOW_SCHEMA_VERSION.value == 4
    assert ZIP_END_OF_CENTRAL_DIRECTORY_FIXED_LENGTH == 22
    assert ZIP_LOCAL_FILE_HEADER_FIXED_LENGTH == 30
    assert ZIP_CENTRAL_DIRECTORY_HEADER_FIXED_LENGTH == 46
    assert ZIP_FILENAME_COPY_COUNT == 2
    assert EXPORT_SESSION_FETCH_COUNT == 100


def test_login_admission_schedule_defaults_keep_their_existing_values() -> None:
    assert LoginAdmissionSettings.FAILURE_RETENTION_SECONDS == 900
    assert LoginAdmissionSettings.MAX_TRACKED_NAMES == 10_000
    assert LoginAdmissionSettings.ZERO_DELAY_FAILURES == 5
    assert LoginAdmissionSettings.EXPONENTIAL_BACKOFF_LAST_FAILURE == 15
    assert LoginAdmissionSettings.MAX_BACKOFF_SECONDS == 900
