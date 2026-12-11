from fastapi import Depends, FastAPI

from filomesa.presentation.api.admin.media import router as admin_media_router
from filomesa.presentation.api.admin.settings import router as admin_settings_router
from filomesa.presentation.api.admin.users import router as admin_users_router
from filomesa.presentation.api.admin.version_info import router as admin_version_info_router
from filomesa.presentation.api.api_key_management import admin_router as admin_api_key_router
from filomesa.presentation.api.api_key_management import router as api_key_router
from filomesa.presentation.api.auth_sessions import router as auth_sessions_router
from filomesa.presentation.api.chat_completions import router as chat_completions_router
from filomesa.presentation.api.chat_export import router as chat_export_router
from filomesa.presentation.api.chat_export_temp import router as chat_export_temp_router
from filomesa.presentation.api.chat_import import router as chat_import_router
from filomesa.presentation.api.chat_message_delete import router as chat_message_delete_router
from filomesa.presentation.api.chat_message_stop import router as chat_message_stop_router
from filomesa.presentation.api.chat_messages import router as chat_messages_router
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.api.chat_session_mutations import router as chat_session_mutations_router
from filomesa.presentation.api.chat_sessions_detail import (
    router as chat_sessions_detail_router,
)
from filomesa.presentation.api.chat_sessions_list import router as chat_sessions_list_router
from filomesa.presentation.api.export_jobs import router as export_jobs_router
from filomesa.presentation.api.health import router as health_router
from filomesa.presentation.api.media import router as media_router
from filomesa.presentation.api.media_management import router as media_management_router
from filomesa.presentation.api.model_lease import router as model_lease_router
from filomesa.presentation.api.providers import router as providers_router
from filomesa.presentation.api.providers import status_router as provider_status_router
from filomesa.presentation.api.runtime_history import router as runtime_history_router
from filomesa.presentation.api.session_auth import router as session_auth_router
from filomesa.presentation.api.status import router as status_router
from filomesa.presentation.api.system_one import router as system_one_router
from filomesa.presentation.api.user_self_service import router as user_self_service_router
from filomesa.presentation.api.user_setting import router as user_setting_router
from filomesa.presentation.api.user_workflow import router as user_workflow_router
from filomesa.presentation.api.workflow_execution import router as workflow_execution_router
from filomesa.presentation.api.workflow_preset import router as workflow_preset_router
from filomesa.presentation.route_composition import (
    ApplicationRouteComposer,
    RouterCompositionSpec,
    RouteRegistrationId,
)
from filomesa.presentation.runtime_contract import RuntimeContractVersionMiddleware

APPLICATION_ROUTER_SPECS = (
    RouterCompositionSpec(registration_id=RouteRegistrationId.SESSION_AUTH, router=session_auth_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.SESSION_AUTH_SESSIONS, router=auth_sessions_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.USER_SELF_SERVICE, router=user_self_service_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.API_KEY, router=api_key_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.ADMIN_API_KEY, router=admin_api_key_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.USER_SETTING, router=user_setting_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.USER_WORKFLOW, router=user_workflow_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.WORKFLOW_EXECUTION, router=workflow_execution_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.WORKFLOW_PRESET, router=workflow_preset_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.ADMIN_USERS, router=admin_users_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.ADMIN_VERSION_INFO, router=admin_version_info_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.ADMIN_SETTINGS, router=admin_settings_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.ADMIN_MEDIA, router=admin_media_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_MODELS, router=chat_models_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_COMPLETIONS, router=chat_completions_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.SYSTEM_ONE, router=system_one_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_SESSIONS_LIST, router=chat_sessions_list_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_SESSIONS_DETAIL, router=chat_sessions_detail_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_SESSION_EXPORT_ZIP, router=chat_export_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.EXPORT_JOBS, router=export_jobs_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_SESSION_EXPORT_TEMP, router=chat_export_temp_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_SESSION_IMPORT_ZIP, router=chat_import_router),
    RouterCompositionSpec(
        registration_id=RouteRegistrationId.CHAT_SESSION_MUTATIONS, router=chat_session_mutations_router
    ),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_MESSAGES, router=chat_messages_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_MESSAGE_DELETE, router=chat_message_delete_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.CHAT_MESSAGE_STOP, router=chat_message_stop_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.RUNTIME_HISTORY, router=runtime_history_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.MEDIA, router=media_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.MEDIA_MANAGEMENT, router=media_management_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.PROVIDERS, router=providers_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.PROVIDER_STATUS, router=provider_status_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.MODEL_LEASE, router=model_lease_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.STATUS, router=status_router),
    RouterCompositionSpec(registration_id=RouteRegistrationId.HEALTH, router=health_router),
)


def register_all_routers(app: FastAPI) -> ApplicationRouteComposer:
    """Register all API routers with the FastAPI application.

    This function encapsulates all presentation layer router dependencies,
    allowing the infrastructure layer to remain independent.

    Args:
        app: FastAPI application instance to register routers with
    """
    from filomesa.presentation.api.csrf import verify_csrf

    app.add_middleware(RuntimeContractVersionMiddleware)

    app.router.dependencies.append(Depends(verify_csrf))

    composer = ApplicationRouteComposer(app)
    from filomesa.presentation.export_job_runtime import initialize_export_jobs

    app.state.initialize_export_jobs = initialize_export_jobs
    for spec in APPLICATION_ROUTER_SPECS:
        composer.include_router(spec)
    return composer
