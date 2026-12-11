"""Repository wiring for the SQLAlchemy Unit of Work."""

from __future__ import annotations

from typing import cast

from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunRepositoryInterface
from filomesa.domain.repositories.api_key_repository import (
    ApiKeyRepositoryInterface,
    ApiKeyUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.auth_session_device_info_repository import (
    AuthSessionDeviceInfoRepositoryInterface,
)
from filomesa.domain.repositories.auth_session_repository import (
    AuthSessionCreatorRepositoryInterface,
    AuthSessionFamilyRevokerRepositoryInterface,
    AuthSessionRepositoryInterface,
    AuthSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_by_id_query import (
    ChatMessageByIdQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_command import (
    ChatMessageCommandRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_list import (
    ChatMessageListRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_query import (
    ChatMessageQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_search_query import (
    ChatMessageSearchQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_command import (
    ChatSessionCommandRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_list_query import (
    ChatSessionListQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_query import (
    ChatSessionQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_retention_query import (
    ChatSessionRetentionQueryRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_recovery_repository import (
    DurableActionRecoveryQueryRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_repository import (
    DurableActionQueryRepositoryInterface,
    DurableActionRepositoryInterface,
    DurableActionStopRepositoryInterface,
)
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
from filomesa.domain.repositories.provider_config_command import (
    ProviderConfigCommandRepositoryInterface,
)
from filomesa.domain.repositories.provider_config_query import (
    ProviderConfigQueryRepositoryInterface,
)
from filomesa.domain.repositories.provider_config_readback_query import (
    ProviderConfigReadbackQueryRepositoryInterface,
)
from filomesa.domain.repositories.refresh_session_repository import (
    RefreshSessionCreatorRepositoryInterface,
    RefreshSessionRepositoryInterface,
    RefreshSessionUserRevokerRepositoryInterface,
)
from filomesa.domain.repositories.runtime_cutover_repository import (
    RuntimeCutoverCreatorRepositoryInterface,
    RuntimeCutoverRepositoryInterface,
)
from filomesa.domain.repositories.system_config_repository import (
    SystemConfigRepositoryInterface,
)
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_command import UserCommandRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.repositories.user_workflow_command import (
    UserWorkflowCommandRepositoryInterface,
)
from filomesa.domain.repositories.user_workflow_query import (
    UserWorkflowQueryRepositoryInterface,
)
from filomesa.domain.repositories.workflow_execution_command import WorkflowExecutionCommandRepositoryInterface
from filomesa.domain.repositories.workflow_execution_query import (
    WorkflowExecutionQueryRepositoryInterface,
)
from filomesa.infrastructure.database.auth_session_repository_access import AuthSessionRepositoryAccessMixin
from filomesa.infrastructure.database.expired_browser_check_user_access import ExpiredBrowserCheckUserAccessMixin
from filomesa.infrastructure.database.export_job_repository_access import ExportJobRepositoryAccessMixin
from filomesa.infrastructure.database.installation_repository_access import InstallationRepositoryAccessMixin
from filomesa.infrastructure.database.model_lease_repository_access import ModelLeaseRepositoryAccessMixin
from filomesa.infrastructure.database.operator_password_reset_access import OperatorPasswordResetAccessMixin
from filomesa.infrastructure.database.setup_repository_access import SetupRepositoryAccessMixin
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories
from filomesa.infrastructure.database.unit_of_work_capability_errors import (
    reject_uow_capability,
)
from filomesa.infrastructure.database.unit_of_work_clock_access import UnitOfWorkClockAccessMixin
from filomesa.infrastructure.database.user_setting_repository_access import UserSettingRepositoryAccessMixin


class UnitOfWorkRepositoryAccessMixin(
    AuthSessionRepositoryAccessMixin,
    InstallationRepositoryAccessMixin,
    SetupRepositoryAccessMixin,
    UnitOfWorkClockAccessMixin,
    ExpiredBrowserCheckUserAccessMixin,
    ModelLeaseRepositoryAccessMixin,
    OperatorPasswordResetAccessMixin,
    UserSettingRepositoryAccessMixin,
    ExportJobRepositoryAccessMixin,
):
    @property
    def _repos(self) -> ActiveRepositories:
        return cast(ActiveRepositories, self._repositories)

    @property
    def user(self) -> UserRepositoryInterface:
        return self._repos.user

    @property
    def local_credential(self) -> LocalCredentialRepositoryInterface:
        return self._repos.local_credential

    @property
    def api_key(self) -> ApiKeyRepositoryInterface:
        return self._repos.api_key

    @property
    def api_key_user_revoker(self) -> ApiKeyUserRevokerRepositoryInterface:
        return self._repos.api_key

    @property
    def refresh_session(self) -> RefreshSessionRepositoryInterface:
        return self._repos.refresh_session

    @property
    def auth_session(self) -> AuthSessionRepositoryInterface:
        return self._repos.auth_session

    @property
    def auth_session_device_info(self) -> AuthSessionDeviceInfoRepositoryInterface:
        return self._repos.auth_session_device_info

    @property
    def auth_session_creator(self) -> AuthSessionCreatorRepositoryInterface:
        return self._repos.auth_session

    @property
    def auth_session_user_revoker(self) -> AuthSessionUserRevokerRepositoryInterface:
        return self._repos.auth_session

    @property
    def auth_session_family_revoker(self) -> AuthSessionFamilyRevokerRepositoryInterface:
        return self._repos.auth_session

    @property
    def refresh_session_creator(self) -> RefreshSessionCreatorRepositoryInterface:
        return self._repos.refresh_session

    @property
    def refresh_session_user_revoker(self) -> RefreshSessionUserRevokerRepositoryInterface:
        return self._repos.refresh_session

    @property
    def system_config(self) -> SystemConfigRepositoryInterface:
        return self._repos.system_config

    @property
    def litellm_catalog_cache(self) -> LiteLLMCatalogCacheRepositoryInterface:
        return self._repos.litellm_catalog_cache

    @property
    def user_by_id_query(self) -> UserByIdQueryRepositoryInterface:
        return self._repos.user

    @property
    def user_command(self) -> UserCommandRepositoryInterface:
        return self._repos.user

    @property
    def chat_session_query(self) -> ChatSessionQueryRepositoryInterface:
        return self._repos.chat_session

    @property
    def chat_session_list_query(self) -> ChatSessionListQueryRepositoryInterface:
        return self._repos.chat_session

    @property
    def chat_session_retention_query(self) -> ChatSessionRetentionQueryRepositoryInterface:
        return self._repos.chat_session

    @property
    def chat_message_query(self) -> ChatMessageQueryRepositoryInterface:
        return self._repos.chat_message

    @property
    def chat_message_search(self) -> ChatMessageSearchQueryRepositoryInterface:
        return self._repos.chat_message

    @property
    def chat_message_list(self) -> ChatMessageListRepositoryInterface:
        return self._repos.chat_message

    @property
    def chat_message_by_id_query(self) -> ChatMessageByIdQueryRepositoryInterface:
        return self._repos.chat_message

    @property
    def media_reference_query(self) -> MediaReferenceQueryRepositoryInterface:
        return self._repos.media_reference_query

    @property
    def media_asset(self) -> MediaAssetRepositoryInterface:
        return self._repos.media_asset

    @property
    def media_asset_command(self) -> MediaAssetCommandRepositoryInterface:
        return self._repos.media_asset

    @property
    def media_asset_lock(self) -> MediaAssetLockRepositoryInterface:
        return self._repos.media_asset

    @property
    def media_asset_list(self) -> MediaAssetListRepositoryInterface:
        return self._repos.media_asset

    @property
    def media_asset_cleanup(self) -> MediaAssetCleanupRepositoryInterface:
        return self._repos.media_asset_cleanup

    @property
    def admin_media_scan_run(self) -> AdminMediaScanRunRepositoryInterface:
        return self._repos.admin_media_scan_run

    @property
    def user_workflow_query(self) -> UserWorkflowQueryRepositoryInterface:
        return self._repos.user_workflow

    @property
    def user_workflow_command(self) -> UserWorkflowCommandRepositoryInterface:
        return self._repos.user_workflow

    @property
    def provider_config_query(self) -> ProviderConfigQueryRepositoryInterface:
        return self._repos.provider_config

    @property
    def provider_config_readback_query(self) -> ProviderConfigReadbackQueryRepositoryInterface:
        return self._repos.provider_config

    @property
    def provider_config_command(self) -> ProviderConfigCommandRepositoryInterface:
        return self._repos.provider_config

    @property
    def workflow_execution_query(self) -> WorkflowExecutionQueryRepositoryInterface:
        return self._repos.workflow_execution_query

    @property
    def chat_session_command(self) -> ChatSessionCommandRepositoryInterface:
        return reject_uow_capability("Protected chat session commands require a runtime-write capability")

    @property
    def chat_message_command(self) -> ChatMessageCommandRepositoryInterface:
        return reject_uow_capability("Protected chat message commands require a runtime-write capability")

    @property
    def workflow_execution_command(self) -> WorkflowExecutionCommandRepositoryInterface:
        return reject_uow_capability("Protected workflow commands require a runtime-write capability")

    @property
    def durable_action(self) -> DurableActionRepositoryInterface:
        return reject_uow_capability("Durable action commands require a runtime-write capability")

    @property
    def durable_action_query(self) -> DurableActionQueryRepositoryInterface:
        return self._repos.durable_action

    @property
    def durable_action_stop(self) -> DurableActionStopRepositoryInterface:
        return reject_uow_capability("Durable action stop commands require a runtime-write capability")

    @property
    def durable_action_recovery(self) -> DurableActionRecoveryQueryRepositoryInterface:
        return reject_uow_capability("Durable action recovery listing requires a runtime-write capability")

    @property
    def runtime_cutover(self) -> RuntimeCutoverRepositoryInterface:
        return reject_uow_capability("Runtime cutover access requires the operator composition root")

    @property
    def runtime_cutover_creator(self) -> RuntimeCutoverCreatorRepositoryInterface:
        return reject_uow_capability("Runtime cutover creation requires the operator composition root")
