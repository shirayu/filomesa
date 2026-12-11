"""Active repository bundle for one SQLAlchemy Unit of Work session."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunRepositoryInterface
from filomesa.domain.repositories.database_clock import DatabaseClockInterface
from filomesa.domain.repositories.durable_action_repository import DurableActionRepositoryInterface
from filomesa.domain.repositories.expired_browser_check_user import ExpiredBrowserCheckUserRepositoryInterface
from filomesa.domain.repositories.export_job_repository import (
    ExportJobCancellationRecoveryRepositoryInterface,
    ExportJobCancellationRepositoryInterface,
    ExportJobCreatorRepositoryInterface,
    ExportJobDeletionRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobListRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
)
from filomesa.domain.repositories.installation_repository import InstallationRepositoryInterface
from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.repositories.media_asset_cleanup_repository import MediaAssetCleanupRepositoryInterface
from filomesa.domain.repositories.media_reference_query import MediaReferenceQueryRepositoryInterface
from filomesa.domain.repositories.model_lease_repository import ModelLeaseRepositoryInterface
from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetRepositoryInterface
from filomesa.domain.repositories.runtime_cutover_repository import RuntimeCutoverRepositoryInterface
from filomesa.domain.repositories.setup_claim_repository import (
    SetupClaimIssuerRepositoryInterface,
    SetupClaimStatusRepositoryInterface,
)
from filomesa.domain.repositories.setup_completion_repository import SetupCompletionRepositoryInterface
from filomesa.domain.repositories.workflow_execution_command import WorkflowExecutionCommandRepositoryInterface
from filomesa.domain.repositories.workflow_execution_query import WorkflowExecutionQueryRepositoryInterface
from filomesa.infrastructure.database.model_lease_coordination import SqlAlchemyModelLeaseCoordination
from filomesa.infrastructure.database.repositories.admin_media_scan_run import AdminMediaScanRunRepositoryImpl
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository
from filomesa.infrastructure.database.repositories.auth_session import AuthSessionRepository
from filomesa.infrastructure.database.repositories.auth_session_device_info import AuthSessionDeviceInfoRepository
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.database_clock import DatabaseClockRepository
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.infrastructure.database.repositories.export_job import ExportJobRepositoryImpl
from filomesa.infrastructure.database.repositories.installation import InstallationRepositoryImpl
from filomesa.infrastructure.database.repositories.litellm_catalog_cache import LiteLLMCatalogCacheRepositoryImpl
from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from filomesa.infrastructure.database.repositories.media_reference import MediaReferenceQueryRepositoryImpl
from filomesa.infrastructure.database.repositories.model_lease import ModelLeaseRepositoryImpl
from filomesa.infrastructure.database.repositories.operator_password_reset import OperatorPasswordResetRepositoryImpl
from filomesa.infrastructure.database.repositories.provider_config import ProviderConfigRepositoryImpl
from filomesa.infrastructure.database.repositories.refresh_session import RefreshSessionRepository
from filomesa.infrastructure.database.repositories.runtime_cutover import RuntimeCutoverRepositoryImpl
from filomesa.infrastructure.database.repositories.setup_claim import SetupClaimRepositoryImpl
from filomesa.infrastructure.database.repositories.setup_completion import SetupCompletionRepositoryImpl
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.repositories.user_setting import UserSettingRepositoryImpl
from filomesa.infrastructure.database.repositories.user_workflow import UserWorkflowRepositoryImpl
from filomesa.infrastructure.database.repositories.workflow_execution import WorkflowExecutionRepositoryImpl
from filomesa.infrastructure.repositories.system_config_repository_impl import SystemConfigRepositoryImpl


class ActiveRepositories:
    """Repositories sharing one SQLAlchemy session."""

    def __init__(
        self,
        *,
        chat_session: ChatSessionRepositoryImpl,
        chat_message: ChatMessageRepositoryImpl,
        user: UserRepository,
        local_credential: LocalCredentialRepositoryInterface,
        api_key: ApiKeyRepository,
        auth_session: AuthSessionRepository,
        auth_session_device_info: AuthSessionDeviceInfoRepository,
        refresh_session: RefreshSessionRepository,
        user_setting: UserSettingRepositoryImpl,
        user_workflow: UserWorkflowRepositoryImpl,
        system_config: SystemConfigRepositoryImpl,
        provider_config: ProviderConfigRepositoryImpl,
        workflow_execution_query: WorkflowExecutionQueryRepositoryInterface,
        workflow_execution_command: WorkflowExecutionCommandRepositoryInterface,
        media_reference_query: MediaReferenceQueryRepositoryInterface,
        media_asset: MediaAssetRepositoryImpl,
        media_asset_cleanup: MediaAssetCleanupRepositoryInterface,
        admin_media_scan_run: AdminMediaScanRunRepositoryInterface,
        durable_action: DurableActionRepositoryInterface,
        installation: InstallationRepositoryInterface,
        operator_password_reset: OperatorPasswordResetRepositoryInterface,
        setup_claim_issuer: SetupClaimIssuerRepositoryInterface,
        setup_claim_status: SetupClaimStatusRepositoryInterface,
        setup_completion: SetupCompletionRepositoryInterface,
        runtime_cutover: RuntimeCutoverRepositoryInterface,
        model_lease: ModelLeaseRepositoryInterface,
        model_lease_coordination: SqlAlchemyModelLeaseCoordination,
        litellm_catalog_cache: LiteLLMCatalogCacheRepositoryImpl,
        database_clock: DatabaseClockInterface,
        expired_browser_check_user: ExpiredBrowserCheckUserRepositoryInterface,
        export_job_creator: ExportJobCreatorRepositoryInterface,
        export_job_query: ExportJobQueryRepositoryInterface,
        export_job_lifecycle: ExportJobLifecycleRepositoryInterface,
        export_job_recovery: ExportJobRecoveryRepositoryInterface,
        export_job_list: ExportJobListRepositoryInterface,
        export_job_cancellation: ExportJobCancellationRepositoryInterface,
        export_job_deletion: ExportJobDeletionRepositoryInterface,
        export_job_cancellation_recovery: ExportJobCancellationRecoveryRepositoryInterface,
    ) -> None:
        self.chat_session = chat_session
        self.chat_message = chat_message
        self.user = user
        self.local_credential = local_credential
        self.api_key = api_key
        self.auth_session = auth_session
        self.auth_session_device_info = auth_session_device_info
        self.refresh_session = refresh_session
        self.user_setting = user_setting
        self.user_workflow = user_workflow
        self.system_config = system_config
        self.provider_config = provider_config
        self.workflow_execution_query = workflow_execution_query
        self.workflow_execution_command = workflow_execution_command
        self.media_reference_query = media_reference_query
        self.media_asset = media_asset
        self.media_asset_cleanup = media_asset_cleanup
        self.admin_media_scan_run = admin_media_scan_run
        self.durable_action = durable_action
        self.installation = installation
        self.operator_password_reset = operator_password_reset
        self.setup_claim_issuer = setup_claim_issuer
        self.setup_claim_status = setup_claim_status
        self.setup_completion = setup_completion
        self.runtime_cutover = runtime_cutover
        self.model_lease = model_lease
        self.model_lease_coordination = model_lease_coordination
        self.litellm_catalog_cache = litellm_catalog_cache
        self.database_clock = database_clock
        self.expired_browser_check_user = expired_browser_check_user
        self.export_job_creator = export_job_creator
        self.export_job_query = export_job_query
        self.export_job_lifecycle = export_job_lifecycle
        self.export_job_recovery = export_job_recovery
        self.export_job_list = export_job_list
        self.export_job_cancellation = export_job_cancellation
        self.export_job_deletion = export_job_deletion
        self.export_job_cancellation_recovery = export_job_cancellation_recovery

    @classmethod
    def create(cls, session: AsyncSession) -> ActiveRepositories:
        """Create all repositories for one Unit of Work session."""
        workflow_execution = WorkflowExecutionRepositoryImpl(session)
        media_impl = MediaAssetRepositoryImpl(session)
        user_repository = UserRepository(session)
        setup_claim_repository = SetupClaimRepositoryImpl(session)
        export_job = ExportJobRepositoryImpl(session)
        return cls(
            chat_session=ChatSessionRepositoryImpl(session),
            chat_message=ChatMessageRepositoryImpl(session),
            user=user_repository,
            local_credential=LocalCredentialRepository(session),
            api_key=ApiKeyRepository(session),
            auth_session=AuthSessionRepository(session),
            auth_session_device_info=AuthSessionDeviceInfoRepository(session),
            refresh_session=RefreshSessionRepository(session),
            user_setting=UserSettingRepositoryImpl(session),
            user_workflow=UserWorkflowRepositoryImpl(session),
            system_config=SystemConfigRepositoryImpl(session),
            provider_config=ProviderConfigRepositoryImpl(session),
            workflow_execution_query=workflow_execution,
            workflow_execution_command=workflow_execution,
            media_reference_query=MediaReferenceQueryRepositoryImpl(session),
            media_asset=media_impl,
            media_asset_cleanup=MediaAssetCleanupRepositoryImpl(session),
            admin_media_scan_run=AdminMediaScanRunRepositoryImpl(session),
            durable_action=DurableActionRepositoryImpl(session),
            installation=InstallationRepositoryImpl(session),
            operator_password_reset=OperatorPasswordResetRepositoryImpl(session),
            setup_claim_issuer=setup_claim_repository,
            setup_claim_status=setup_claim_repository,
            setup_completion=SetupCompletionRepositoryImpl(session),
            runtime_cutover=RuntimeCutoverRepositoryImpl(session),
            model_lease=ModelLeaseRepositoryImpl(session),
            model_lease_coordination=SqlAlchemyModelLeaseCoordination(session),
            litellm_catalog_cache=LiteLLMCatalogCacheRepositoryImpl(session),
            database_clock=DatabaseClockRepository(session),
            expired_browser_check_user=user_repository,
            export_job_creator=export_job,
            export_job_query=export_job,
            export_job_lifecycle=export_job,
            export_job_recovery=export_job,
            export_job_list=export_job,
            export_job_cancellation=export_job,
            export_job_deletion=export_job,
            export_job_cancellation_recovery=export_job,
        )
