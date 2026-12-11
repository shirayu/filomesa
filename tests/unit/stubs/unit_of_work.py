"""Stub implementation of UnitOfWorkInterface for testing."""

from datetime import UTC, datetime
from typing import Any, Never

from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunRepositoryInterface
from filomesa.domain.repositories.auth_session_repository import (
    AuthSessionActiveQueryRepositoryInterface,
    AuthSessionCreatorRepositoryInterface,
    AuthSessionFamilyRevokerRepositoryInterface,
    AuthSessionTargetRepositoryInterface,
    AuthSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.database_clock import DatabaseClockInterface
from filomesa.domain.repositories.durable_action_recovery_repository import (
    DurableActionRecoveryQueryRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_repository import (
    DurableActionQueryRepositoryInterface,
    DurableActionStopRepositoryInterface,
)
from filomesa.domain.repositories.expired_browser_check_user import (
    ExpiredBrowserCheckUserRepositoryInterface,
)
from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRepositoryInterface
from filomesa.domain.repositories.media_reference_query import MediaReferenceQueryRepositoryInterface
from filomesa.domain.repositories.refresh_session_repository import (
    RefreshSessionCreatorRepositoryInterface,
    RefreshSessionTargetRevokerRepositoryInterface,
    RefreshSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.runtime_cutover_repository import (
    RuntimeCutoverCreatorRepositoryInterface,
    RuntimeCutoverRepositoryInterface,
)
from filomesa.domain.repositories.system_config_repository import SystemConfigRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_command import UserCommandRepositoryInterface

from .admin_media_scan_run_repository import StubAdminMediaScanRunRepository
from .api_key_repositories import StubApiKeyRepository
from .auth_session_repositories import StubAuthSessionDeviceInfoRepository, StubAuthSessionRepository
from .chat_message_repositories import StubChatMessageCommandRepository, StubChatMessageQueryRepository
from .chat_session_repositories import StubChatSessionCommandRepository, StubChatSessionQueryRepository
from .durable_action_repository import StubDurableActionRepository
from .export_job_repository import StubExportJobRepository
from .export_job_unit_of_work import ExportJobUnitOfWorkStubMixin
from .litellm_catalog_cache_repository import StubLiteLLMCatalogCacheRepository
from .media_asset_repositories import StubMediaAssetRepository
from .media_reference_repositories import StubMediaReferenceQueryRepository
from .operator_unit_of_work import OperatorUnitOfWorkStubMixin
from .provider_config_repositories import (
    StubProviderConfigCommandRepository,
    StubProviderConfigQueryRepository,
)
from .refresh_session_repositories import StubRefreshSessionRepository
from .runtime_cutover_repository import StubRuntimeCutoverRepository
from .system_config_repositories import StubSystemConfigRepository
from .user_repositories import (
    StubLocalCredentialRepository,
    StubUserByIdQueryRepository,
    StubUserRepository,
)
from .user_setting_repositories import StubUserSettingCommandRepository, StubUserSettingQueryRepository
from .user_workflow_repositories import StubUserWorkflowCommandRepository, StubUserWorkflowQueryRepository
from .workflow_execution_repositories import (
    StubWorkflowExecutionCommandRepository,
    StubWorkflowExecutionQueryRepository,
)


class StubUnitOfWork(ExportJobUnitOfWorkStubMixin, OperatorUnitOfWorkStubMixin, UnitOfWorkInterface):
    """Stub implementation of UnitOfWorkInterface for testing.

    This stub provides in-memory repository implementations suitable for unit testing.
    All repository data is stored in memory and can be manipulated directly for test setup.
    """

    def __init__(
        self,
        *,
        durable_action: StubDurableActionRepository | None = None,
        initialize_session_settlements: bool = False,
        installation: Any = None,
        setup_claim_issuer: Any = None,
        setup_claim_status: Any = None,
        setup_completion: Any = None,
    ) -> None:
        """Initialize stub unit of work with in-memory repositories."""
        self._durable_action = durable_action or StubDurableActionRepository()

        self._chat_session_query = StubChatSessionQueryRepository()
        self._chat_session_command = StubChatSessionCommandRepository(
            self._chat_session_query,
            self._durable_action,
            initialize_session_settlements,
        )

        # Chat message repositories with shared storage
        self._chat_message_query = StubChatMessageQueryRepository()
        self._chat_message_command = StubChatMessageCommandRepository(
            self._chat_message_query,
            self._durable_action,
        )
        self._media_reference_query = StubMediaReferenceQueryRepository()
        self._media_asset = StubMediaAssetRepository()
        self._admin_media_scan_run = StubAdminMediaScanRunRepository()
        self._runtime_cutover = StubRuntimeCutoverRepository()
        self._installation = installation if installation is not None else object()
        self._setup_claim_issuer = setup_claim_issuer if setup_claim_issuer is not None else object()
        self._setup_claim_status = setup_claim_status if setup_claim_status is not None else object()
        self._setup_completion = setup_completion if setup_completion is not None else object()

        self._user = StubUserRepository()
        self._local_credential = StubLocalCredentialRepository(self._user)
        self._user_by_id_query = StubUserByIdQueryRepository(self._user)

        self._api_key = StubApiKeyRepository()
        self._auth_session = StubAuthSessionRepository()
        self._auth_session_device_info = StubAuthSessionDeviceInfoRepository()
        self._refresh_session = StubRefreshSessionRepository()
        self._database_clock = _StubDatabaseClock()

        self._system_config = StubSystemConfigRepository()
        self._export_job_creator = StubExportJobRepository()
        self._export_job_query = StubExportJobRepository()
        self._export_job_lifecycle = StubExportJobRepository()
        self._export_job_recovery = StubExportJobRepository()
        self._litellm_catalog_cache = StubLiteLLMCatalogCacheRepository()

        self._user_setting_query = StubUserSettingQueryRepository()
        self._user_setting_command = StubUserSettingCommandRepository(self._user_setting_query)

        self._provider_config_query = StubProviderConfigQueryRepository()
        self._provider_config_command = StubProviderConfigCommandRepository(self._provider_config_query)

        self._user_workflow_query = StubUserWorkflowQueryRepository()
        self._user_workflow_command = StubUserWorkflowCommandRepository(self._user_workflow_query)

        # Workflow execution history repositories with shared storage
        self._workflow_execution_command = StubWorkflowExecutionCommandRepository()
        self._workflow_execution_query = StubWorkflowExecutionQueryRepository(self._workflow_execution_command)

        # Transaction state
        self._committed = False
        self._rolled_back = False

    @property
    def installation(self) -> Any:
        """Get the unused installation repository placeholder."""
        return self._installation

    @property
    def setup_claim_status(self) -> Any:
        """Get the unused setup claim status repository placeholder."""
        return self._setup_claim_status

    @property
    def setup_completion(self) -> Any:
        """Get the unused setup completion repository placeholder."""
        return self._setup_completion

    @property
    def chat_session_query(self) -> StubChatSessionQueryRepository:
        """Get chat session query repository."""
        return self._chat_session_query

    @property
    def database_clock(self) -> DatabaseClockInterface:
        """Get the deterministic database clock stub."""
        return self._database_clock

    @property
    def expired_browser_check_user(self) -> ExpiredBrowserCheckUserRepositoryInterface:
        return self._user

    @property
    def chat_session_list_query(self) -> StubChatSessionQueryRepository:
        """Get chat session list query repository."""
        return self._chat_session_query

    @property
    def chat_session_retention_query(self) -> StubChatSessionQueryRepository:
        """Get chat session retention query repository."""
        return self._chat_session_query

    @property
    def chat_session_command(self) -> StubChatSessionCommandRepository:
        """Get chat session command repository."""
        return self._chat_session_command

    @property
    def user(self) -> StubUserRepository:
        """Get user repository."""
        return self._user

    @property
    def local_credential(self) -> StubLocalCredentialRepository:
        """Get the local credential repository stub."""
        return self._local_credential

    @property
    def api_key(self) -> StubApiKeyRepository:
        """Get API key repository."""
        return self._api_key

    @property
    def api_key_user_revoker(self) -> StubApiKeyRepository:
        return self._api_key

    @property
    def refresh_session(self) -> StubRefreshSessionRepository:
        """Get refresh session repository."""
        return self._refresh_session

    @property
    def refresh_session_target_revoker(self) -> RefreshSessionTargetRevokerRepositoryInterface:
        """Get single-session refresh revocation repository."""
        return self._refresh_session

    @property
    def auth_session(self) -> StubAuthSessionRepository:
        """Get auth session repository."""
        return self._auth_session

    @property
    def auth_session_device_info(self) -> StubAuthSessionDeviceInfoRepository:
        return self._auth_session_device_info

    @property
    def auth_session_active_query(self) -> AuthSessionActiveQueryRepositoryInterface:
        """Get active auth session query repository."""
        return self._auth_session

    @property
    def auth_session_target(self) -> AuthSessionTargetRepositoryInterface:
        """Get auth session target repository."""
        return self._auth_session

    @property
    def auth_session_creator(self) -> AuthSessionCreatorRepositoryInterface:
        """Get auth session creation repository."""
        return self._auth_session

    @property
    def auth_session_user_revoker(self) -> AuthSessionUserRevokerRepositoryInterface:
        """Get auth session user revocation repository."""
        return self._auth_session

    @property
    def auth_session_family_revoker(self) -> AuthSessionFamilyRevokerRepositoryInterface:
        """Get auth session family revocation repository."""
        return self._auth_session

    @property
    def refresh_session_creator(self) -> RefreshSessionCreatorRepositoryInterface:
        """Get refresh session creation repository."""
        return self._refresh_session

    @property
    def refresh_session_user_revoker(self) -> RefreshSessionUserRevokerRepositoryInterface:
        """Get refresh session user revocation repository."""
        return self._refresh_session

    @property
    def system_config(self) -> SystemConfigRepositoryInterface:
        """Get system config repository."""
        return self._system_config

    @property
    def litellm_catalog_cache(self) -> LiteLLMCatalogCacheRepositoryInterface:
        return self._litellm_catalog_cache

    @property
    def user_by_id_query(self) -> StubUserByIdQueryRepository:
        """Get user by ID query repository."""
        return self._user_by_id_query

    @property
    def user_command(self) -> UserCommandRepositoryInterface:
        """Get user command repository."""
        return self._user

    @property
    def chat_message_query(self) -> StubChatMessageQueryRepository:
        """Get chat message query repository."""
        return self._chat_message_query

    @property
    def chat_message_search(self) -> StubChatMessageQueryRepository:
        """Get chat message search repository."""
        return self._chat_message_query

    @property
    def chat_message_list(self) -> StubChatMessageQueryRepository:
        """Get chat message list repository."""
        return self._chat_message_query

    @property
    def chat_message_by_id_query(self) -> StubChatMessageQueryRepository:
        """Get chat message by ID query repository."""
        return self._chat_message_query

    @property
    def chat_message_command(self) -> StubChatMessageCommandRepository:
        """Get chat message command repository."""
        return self._chat_message_command

    @property
    def media_reference_query(self) -> MediaReferenceQueryRepositoryInterface:
        """Get media reference query repository."""
        return self._media_reference_query

    @property
    def media_asset(self) -> StubMediaAssetRepository:
        """Get media asset repository."""
        return self._media_asset

    @property
    def media_asset_command(self) -> StubMediaAssetRepository:
        return self._media_asset

    @property
    def media_asset_lock(self) -> StubMediaAssetRepository:
        return self._media_asset

    @property
    def media_asset_list(self) -> StubMediaAssetRepository:
        return self._media_asset

    @property
    def media_asset_cleanup(self) -> StubMediaAssetRepository:
        """Get media asset cleanup repository."""
        return self._media_asset

    @property
    def admin_media_scan_run(self) -> AdminMediaScanRunRepositoryInterface:
        """Get admin media scan run repository."""
        return self._admin_media_scan_run

    @property
    def durable_action(self) -> StubDurableActionRepository:
        return self._durable_action

    @property
    def durable_action_query(self) -> DurableActionQueryRepositoryInterface:
        return self._durable_action

    @property
    def durable_action_stop(self) -> DurableActionStopRepositoryInterface:
        return self._durable_action

    @property
    def durable_action_recovery(self) -> DurableActionRecoveryQueryRepositoryInterface:
        return self._durable_action

    @property
    def runtime_cutover(self) -> RuntimeCutoverRepositoryInterface:
        return self._runtime_cutover

    @property
    def runtime_cutover_creator(self) -> RuntimeCutoverCreatorRepositoryInterface:
        return self._runtime_cutover

    @property
    def user_setting_query(self) -> StubUserSettingQueryRepository:
        """Get user setting query repository."""
        return self._user_setting_query

    @property
    def user_setting_command(self) -> StubUserSettingCommandRepository:
        """Get user setting command repository."""
        return self._user_setting_command

    @property
    def provider_config_query(self) -> StubProviderConfigQueryRepository:
        """Get provider config query repository."""
        return self._provider_config_query

    @property
    def provider_config_readback_query(self) -> StubProviderConfigQueryRepository:
        """Get the narrow provider config readback query repository."""
        return self._provider_config_query

    @property
    def provider_config_command(self) -> StubProviderConfigCommandRepository:
        """Get provider config command repository."""
        return self._provider_config_command

    @property
    def user_workflow_query(self) -> StubUserWorkflowQueryRepository:
        """Get user workflow query repository."""
        return self._user_workflow_query

    @property
    def user_workflow_command(self) -> StubUserWorkflowCommandRepository:
        """Get user workflow command repository."""
        return self._user_workflow_command

    @property
    def workflow_execution_query(self) -> StubWorkflowExecutionQueryRepository:
        """Get workflow execution query repository."""
        return self._workflow_execution_query

    @property
    def workflow_execution_command(self) -> StubWorkflowExecutionCommandRepository:
        """Get workflow execution command repository."""
        return self._workflow_execution_command

    def _reject_model_lease_capability(self) -> Never:
        raise RuntimeError("StubUnitOfWork does not provide model lease capabilities")

    @property
    def model_lease(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_query(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_acquire(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_renew(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_release(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_release_all(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_list(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_scheduler_query(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_coordination(self) -> Never:
        return self._reject_model_lease_capability()

    @property
    def model_lease_provider_failure(self) -> Never:
        return self._reject_model_lease_capability()

    async def commit(self) -> None:
        """Mark transaction as committed."""
        self._committed = True

    async def rollback(self) -> None:
        """Mark transaction as rolled back."""
        self._rolled_back = True

    async def __aenter__(self) -> StubUnitOfWork:
        """Enter context manager."""
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Exit context manager - rollback on exception."""
        if exc_type is not None and not self._committed:
            await self.rollback()

    def assert_committed(self) -> None:
        """Assert that commit was called."""
        assert self._committed, "UnitOfWork.commit() was not called"

    def assert_not_committed(self) -> None:
        """Assert that commit was not called."""
        assert not self._committed, "UnitOfWork.commit() was called unexpectedly"

    def assert_rolled_back(self) -> None:
        """Assert that rollback was called."""
        assert self._rolled_back, "UnitOfWork.rollback() was not called"

    def freeze_database_clock(self, now: datetime) -> None:
        """Set the deterministic database clock's current time for this test."""
        self._database_clock.now = now

    def reset(self) -> None:
        """Reset transaction state for reuse in tests."""
        self._committed = False
        self._rolled_back = False


class _StubDatabaseClock(DatabaseClockInterface):
    """Database clock stub whose value can be controlled by tests."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    async def get_now(self) -> datetime:
        return self.now
