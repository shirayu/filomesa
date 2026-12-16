"""Inventory-owned runtime route registration and request-local proof."""

from collections.abc import Callable, Iterable, Mapping
from types import MappingProxyType
from typing import Any, ParamSpec, TypeVar

from fastapi import APIRouter, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_contract import (
    RUNTIME_ENDPOINT_INVENTORY,
    RuntimeCapability,
    RuntimeEndpointContract,
    RuntimeMethod,
)


class RuntimeRouteRegistration(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    endpoint_id: RuntimeEndpointId


class PublicRuntimeWriteRegistrationProof(BaseModel):
    """Request-local identity for an inventory-owned runtime-write route."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    endpoint_id: RuntimeEndpointId
    method: RuntimeMethod
    path_template: str


class RuntimeWriteDependencyContract(BaseModel):
    """Required root-to-provider edge identity for a runtime-write handler."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    handler_parameter: str
    consumer_module: str
    consumer_name: str
    consumer_parameter: str


_CHAT_DEPENDENCIES_MODULE = "filomesa.presentation.dependencies.chat_usecase_dependencies"
_USER_DEPENDENCIES_MODULE = "filomesa.presentation.dependencies.user_usecase_dependencies"
RUNTIME_WRITE_DEPENDENCY_CONTRACTS: Mapping[RuntimeEndpointId, RuntimeWriteDependencyContract] = MappingProxyType(
    {
        RuntimeEndpointId.EXPORT_JOB_CREATE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_export_job_create_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.EXPORT_JOB_STATUS: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_export_job_status_usecase",
            consumer_parameter="unit_of_work",
        ),
        RuntimeEndpointId.EXPORT_JOB_CANCEL: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_export_job_cancel_usecase",
            consumer_parameter="unit_of_work",
        ),
        RuntimeEndpointId.EXPORT_JOB_DELETE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_export_job_delete_usecase",
            consumer_parameter="unit_of_work",
        ),
        RuntimeEndpointId.ADMIN_USER_DELETE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_USER_DEPENDENCIES_MODULE,
            consumer_name="get_delete_user_usecase",
            consumer_parameter="unit_of_work",
        ),
        RuntimeEndpointId.SESSION_CREATE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_save_chat_messages_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_IMPORT: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_save_chat_messages_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_IMPORT_ZIP: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_import_chat_with_media_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_IMPORT_ZIP_TEMPORARY: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.export_dependencies",
            consumer_name="get_import_temporary_chat_with_media_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_REPLACE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_save_chat_messages_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_TITLE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_update_chat_session_title_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.SESSION_DELETE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_delete_chat_session_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.MESSAGE_DELETE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_delete_chat_message_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.BRANCH_DELETE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_delete_chat_messages_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.STREAM_OPEN: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_send_chat_message_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.STREAM_CONTINUE: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_continue_assistant_message_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.STREAM_STOP: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module=_CHAT_DEPENDENCIES_MODULE,
            consumer_name="get_stop_persisted_stream_usecase",
            consumer_parameter="uow",
        ),
        RuntimeEndpointId.WORKFLOW_EXECUTION_APPEND: RuntimeWriteDependencyContract(
            handler_parameter="usecase",
            consumer_module="filomesa.presentation.dependencies.workflow_execution_usecase_dependencies",
            consumer_name="get_append_workflow_execution_usecase",
            consumer_parameter="uow",
        ),
    }
)


_P = ParamSpec("_P")
_R = TypeVar("_R")
_RUNTIME_REGISTRATION_ATTRIBUTE = "__runtime_route_registration__"


def inventory_contracts(endpoint_id: RuntimeEndpointId) -> tuple[RuntimeEndpointContract, ...]:
    contracts = tuple(contract for contract in RUNTIME_ENDPOINT_INVENTORY if contract.endpoint_id == endpoint_id)
    if not contracts:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, f"runtime endpoint {endpoint_id.value} is absent from the inventory"
        )
    return contracts


class RuntimeAPIRouter(APIRouter):
    """Router that generates runtime routes from the checked-in inventory."""

    def runtime_endpoint(
        self,
        endpoint_id: RuntimeEndpointId,
        **route_options: Any,
    ) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
        if any(
            registration_for_route(route) == RuntimeRouteRegistration(endpoint_id=endpoint_id)
            for route in self.routes
            if isinstance(route, APIRoute)
        ):
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"runtime endpoint {endpoint_id.value} is registered more than once",
            )
        contracts = inventory_contracts(endpoint_id)
        methods = {contract.method for contract in contracts}
        paths = {contract.path_template for contract in contracts}
        if len(methods) != 1 or len(paths) != 1:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"runtime endpoint {endpoint_id.value} does not have one route identity",
            )
        method = next(iter(methods))
        path = next(iter(paths))
        router_path = path.removeprefix(self.prefix)
        if self.prefix and router_path == path:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"runtime endpoint {endpoint_id.value} is outside router prefix {self.prefix}",
            )
        registration = RuntimeRouteRegistration(endpoint_id=endpoint_id)

        def decorate(endpoint: Callable[_P, _R]) -> Callable[_P, _R]:
            if hasattr(endpoint, _RUNTIME_REGISTRATION_ATTRIBUTE):
                raise AppException(
                    ServerErrorCode.CONFIGURATION_ERROR,
                    f"runtime endpoint {endpoint_id.value} is registered more than once",
                )
            setattr(endpoint, _RUNTIME_REGISTRATION_ATTRIBUTE, registration)
            super(RuntimeAPIRouter, self).add_api_route(
                router_path,
                endpoint,
                methods=[method.value],
                **route_options,
            )
            return endpoint

        return decorate


def registration_for_route(route: APIRoute) -> RuntimeRouteRegistration | None:
    registration = getattr(route.endpoint, _RUNTIME_REGISTRATION_ATTRIBUTE, None)
    return registration if isinstance(registration, RuntimeRouteRegistration) else None


def collect_runtime_route_contracts(routes: Iterable[APIRoute]) -> tuple[RuntimeEndpointContract, ...]:
    return tuple(
        contract
        for route in routes
        if (registration := registration_for_route(route)) is not None
        for contract in inventory_contracts(registration.endpoint_id)
        if contract.method.value in (route.methods or set()) and contract.path_template == route.path
    )


def require_public_runtime_write_registration(request: Request) -> PublicRuntimeWriteRegistrationProof:
    """Grant runtime-write identity only to the route selected for this request."""

    route = request.scope.get("route")
    if not isinstance(route, APIRoute):
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "public runtime-write provider requires an APIRoute")
    registration = registration_for_route(route)
    if registration is None:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, "public runtime-write provider requires inventory registration"
        )
    contracts = inventory_contracts(registration.endpoint_id)
    matching = tuple(
        contract
        for contract in contracts
        if contract.capability == RuntimeCapability.WRITE
        and contract.path_template == route.path
        and contract.method.value == request.method
    )
    if not matching:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, "public runtime-write provider route identity does not match inventory"
        )
    return PublicRuntimeWriteRegistrationProof(
        endpoint_id=registration.endpoint_id,
        method=matching[0].method,
        path_template=matching[0].path_template,
    )
