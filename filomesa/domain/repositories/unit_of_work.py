"""Unit of Work transaction boundary interface."""

from types import TracebackType
from typing import Protocol, runtime_checkable

import filomesa.domain.repositories.api_key_repository as api_keys
from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunRepositoryInterface
from filomesa.domain.repositories.auth_session_device_info_repository import AuthSessionDeviceInfoRepositoryInterface
from filomesa.domain.repositories.auth_session_repository import (
    AuthSessionActiveQueryRepositoryInterface,
    AuthSessionCreatorRepositoryInterface,
    AuthSessionFamilyRevokerRepositoryInterface,
    AuthSessionRepositoryInterface,
    AuthSessionTargetRepositoryInterface,
    AuthSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_by_id_query import ChatMessageByIdQueryRepositoryInterface
from filomesa.domain.repositories.chat_message_command import ChatMessageCommandRepositoryInterface
from filomesa.domain.repositories.chat_message_list import ChatMessageListRepositoryInterface
from filomesa.domain.repositories.chat_message_query import ChatMessageQueryRepositoryInterface
from filomesa.domain.repositories.chat_message_search_query import ChatMessageSearchQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_command import ChatSessionCommandRepositoryInterface
from filomesa.domain.repositories.chat_session_list_query import ChatSessionListQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_retention_query import ChatSessionRetentionQueryRepositoryInterface
from filomesa.domain.repositories.database_clock import DatabaseClockInterface
from filomesa.domain.repositories.durable_action_recovery_repository import (
    DurableActionRecoveryQueryRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_repository import (
    DurableActionQueryRepositoryInterface,
    DurableActionRepositoryInterface,
    DurableActionStopRepositoryInterface,
)
from filomesa.domain.repositories.expired_browser_check_user import ExpiredBrowserCheckUserRepositoryInterface
from filomesa.domain.repositories.export_job_repository import (
    ExportJobCreatorRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
    ExportJobUnitOfWorkInterface,
)
from filomesa.domain.repositories.installation_repository import InstallationRepositoryInterface
from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRepositoryInterface
from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.repositories.media_asset_cleanup_repository import MediaAssetCleanupRepositoryInterface
from filomesa.domain.repositories.media_asset_repository import (
    MediaAssetCommandRepositoryInterface,
    MediaAssetListRepositoryInterface,
    MediaAssetLockRepositoryInterface,
    MediaAssetRepositoryInterface,
)
from filomesa.domain.repositories.media_reference_query import MediaReferenceQueryRepositoryInterface
from filomesa.domain.repositories.model_lease_repository import (
    ModelLeaseAcquireRepositoryInterface,
    ModelLeaseListRepositoryInterface,
    ModelLeaseProviderFailureRepositoryInterface,
    ModelLeaseQueryRepositoryInterface,
    ModelLeaseReleaseAllRepositoryInterface,
    ModelLeaseReleaseRepositoryInterface,
    ModelLeaseRenewRepositoryInterface,
    ModelLeaseRepositoryInterface,
    ModelLeaseSchedulerQueryRepositoryInterface,
)
from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetRepositoryInterface
from filomesa.domain.repositories.provider_config_command import ProviderConfigCommandRepositoryInterface
from filomesa.domain.repositories.provider_config_query import ProviderConfigQueryRepositoryInterface
from filomesa.domain.repositories.provider_config_readback_query import ProviderConfigReadbackQueryRepositoryInterface
from filomesa.domain.repositories.refresh_session_repository import (
    RefreshSessionCreatorRepositoryInterface,
    RefreshSessionRepositoryInterface,
    RefreshSessionTargetRevokerRepositoryInterface,
    RefreshSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.runtime_cutover_repository import (
    RuntimeCutoverCreatorRepositoryInterface,
    RuntimeCutoverRepositoryInterface,
)
from filomesa.domain.repositories.setup_claim_repository import (
    SetupClaimIssuerRepositoryInterface,
    SetupClaimStatusRepositoryInterface,
)
from filomesa.domain.repositories.setup_completion_repository import SetupCompletionRepositoryInterface
from filomesa.domain.repositories.system_config_repository import SystemConfigRepositoryInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_command import UserCommandRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.repositories.user_setting_command import UserSettingCommandRepositoryInterface
from filomesa.domain.repositories.user_setting_query import UserSettingQueryRepositoryInterface
from filomesa.domain.repositories.user_workflow_command import UserWorkflowCommandRepositoryInterface
from filomesa.domain.repositories.user_workflow_query import UserWorkflowQueryRepositoryInterface
from filomesa.domain.repositories.workflow_execution_command import WorkflowExecutionCommandRepositoryInterface
from filomesa.domain.repositories.workflow_execution_query import WorkflowExecutionQueryRepositoryInterface
from filomesa.domain.services.model_lease_coordination import ModelLeaseCoordinationInterface


@runtime_checkable
class UnitOfWorkInterface(ExportJobUnitOfWorkInterface, Protocol):
    @property
    def installation(self) -> InstallationRepositoryInterface: ...  # pragma: no cover
    @property
    def database_clock(self) -> DatabaseClockInterface: ...  # pragma: no cover

    @property
    def expired_browser_check_user(self) -> ExpiredBrowserCheckUserRepositoryInterface: ...  # pragma: no cover

    @property
    def user(self) -> UserRepositoryInterface: ...  # pragma: no cover

    @property
    def local_credential(self) -> LocalCredentialRepositoryInterface: ...  # pragma: no cover

    @property
    def api_key(self) -> api_keys.ApiKeyRepositoryInterface: ...  # pragma: no cover
    @property
    def api_key_user_revoker(self) -> api_keys.ApiKeyUserRevokerRepositoryInterface: ...  # pragma: no cover
    @property
    def refresh_session(self) -> RefreshSessionRepositoryInterface: ...  # pragma: no cover

    @property
    def refresh_session_target_revoker(self) -> RefreshSessionTargetRevokerRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session(self) -> AuthSessionRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_active_query(self) -> AuthSessionActiveQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_target(self) -> AuthSessionTargetRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_creator(self) -> AuthSessionCreatorRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_user_revoker(self) -> AuthSessionUserRevokerRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_family_revoker(self) -> AuthSessionFamilyRevokerRepositoryInterface: ...  # pragma: no cover

    @property
    def auth_session_device_info(self) -> AuthSessionDeviceInfoRepositoryInterface: ...  # pragma: no cover

    @property
    def refresh_session_creator(self) -> RefreshSessionCreatorRepositoryInterface: ...  # pragma: no cover

    @property
    def refresh_session_user_revoker(self) -> RefreshSessionUserRevokerRepositoryInterface: ...  # pragma: no cover

    @property
    def system_config(self) -> SystemConfigRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_creator(self) -> ExportJobCreatorRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_query(self) -> ExportJobQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_lifecycle(self) -> ExportJobLifecycleRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_recovery(self) -> ExportJobRecoveryRepositoryInterface: ...  # pragma: no cover

    @property
    def litellm_catalog_cache(self) -> LiteLLMCatalogCacheRepositoryInterface: ...  # pragma: no cover

    @property
    def user_by_id_query(self) -> UserByIdQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def user_command(self) -> UserCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_session_query(self) -> ChatSessionQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_session_list_query(self) -> ChatSessionListQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_session_retention_query(self) -> ChatSessionRetentionQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_session_command(self) -> ChatSessionCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_message_query(self) -> ChatMessageQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_message_search(self) -> ChatMessageSearchQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_message_list(self) -> ChatMessageListRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_message_by_id_query(self) -> ChatMessageByIdQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def chat_message_command(self) -> ChatMessageCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def media_reference_query(self) -> MediaReferenceQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def media_asset(self) -> MediaAssetRepositoryInterface: ...  # pragma: no cover

    @property
    def media_asset_command(self) -> MediaAssetCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def media_asset_lock(self) -> MediaAssetLockRepositoryInterface: ...  # pragma: no cover

    @property
    def media_asset_list(self) -> MediaAssetListRepositoryInterface: ...  # pragma: no cover

    @property
    def media_asset_cleanup(self) -> MediaAssetCleanupRepositoryInterface: ...  # pragma: no cover

    @property
    def admin_media_scan_run(self) -> AdminMediaScanRunRepositoryInterface: ...  # pragma: no cover

    @property
    def user_setting_query(self) -> UserSettingQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def user_setting_command(self) -> UserSettingCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def user_workflow_query(self) -> UserWorkflowQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def user_workflow_command(self) -> UserWorkflowCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def provider_config_query(self) -> ProviderConfigQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def provider_config_readback_query(self) -> ProviderConfigReadbackQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def provider_config_command(self) -> ProviderConfigCommandRepositoryInterface: ...  # pragma: no cover

    @property
    def workflow_execution_query(self) -> WorkflowExecutionQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def workflow_execution_command(self) -> WorkflowExecutionCommandRepositoryInterface:
        """Get workflow execution command repository instance."""
        ...  # pragma: no cover

    @property
    def durable_action(self) -> DurableActionRepositoryInterface: ...  # pragma: no cover

    @property
    def durable_action_query(self) -> DurableActionQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def durable_action_stop(self) -> DurableActionStopRepositoryInterface: ...  # pragma: no cover

    @property
    def durable_action_recovery(self) -> DurableActionRecoveryQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def runtime_cutover(self) -> RuntimeCutoverRepositoryInterface: ...  # pragma: no cover
    @property
    def runtime_cutover_creator(self) -> RuntimeCutoverCreatorRepositoryInterface: ...  # pragma: no cover
    @property
    def operator_password_reset(self) -> OperatorPasswordResetRepositoryInterface: ...  # pragma: no cover
    @property
    def setup_claim_issuer(self) -> SetupClaimIssuerRepositoryInterface: ...  # pragma: no cover
    @property
    def setup_claim_status(self) -> SetupClaimStatusRepositoryInterface: ...  # pragma: no cover
    @property
    def setup_completion(self) -> SetupCompletionRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease(self) -> ModelLeaseRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_query(self) -> ModelLeaseQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_acquire(self) -> ModelLeaseAcquireRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_renew(self) -> ModelLeaseRenewRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_release(self) -> ModelLeaseReleaseRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_release_all(self) -> ModelLeaseReleaseAllRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_list(self) -> ModelLeaseListRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_scheduler_query(self) -> ModelLeaseSchedulerQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover

    @property
    def model_lease_provider_failure(self) -> ModelLeaseProviderFailureRepositoryInterface: ...  # pragma: no cover

    async def commit(self) -> None: ...  # pragma: no cover

    async def rollback(self) -> None: ...  # pragma: no cover

    async def __aenter__(self) -> UnitOfWorkInterface: ...  # pragma: no cover

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None: ...  # pragma: no cover
