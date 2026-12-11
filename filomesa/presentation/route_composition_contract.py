"""Closed models for application route composition."""

from __future__ import annotations

from enum import StrEnum

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from starlette.types import ASGIApp

from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.presentation.route_matcher import PathMatcherSpec


class RouteRegistrationId(StrEnum):
    FRAMEWORK = "framework"
    SESSION_AUTH = "session-auth"
    SESSION_AUTH_SESSIONS = "session-auth-sessions"
    USER_SELF_SERVICE = "user-self-service"
    API_KEY = "api-key"
    ADMIN_API_KEY = "admin-api-key"
    USER_SETTING = "user-setting"
    USER_WORKFLOW = "user-workflow"
    WORKFLOW_EXECUTION = "workflow-execution"
    WORKFLOW_PRESET = "workflow-preset"
    ADMIN_USERS = "admin-users"
    ADMIN_VERSION_INFO = "admin-version-info"
    ADMIN_SETTINGS = "admin-settings"
    ADMIN_MEDIA = "admin-media"
    CHAT_MODELS = "chat-models"
    CHAT_COMPLETIONS = "chat-completions"
    SYSTEM_ONE = "system-one"
    CHAT_SESSIONS_LIST = "chat-sessions-list"
    CHAT_SESSIONS_DETAIL = "chat-sessions-detail"
    CHAT_SESSION_EXPORT_ZIP = "chat-session-export-zip"
    EXPORT_JOBS = "export-jobs"
    CHAT_SESSION_EXPORT_TEMP = "chat-session-export-temp"
    CHAT_SESSION_IMPORT_ZIP = "chat-session-import-zip"
    CHAT_SESSION_MUTATIONS = "chat-session-mutations"
    CHAT_MESSAGES = "chat-messages"
    CHAT_MESSAGE_DELETE = "chat-message-delete"
    CHAT_MESSAGE_STOP = "chat-message-stop"
    RUNTIME_HISTORY = "runtime-history"
    MEDIA = "media"
    MEDIA_MANAGEMENT = "media-management"
    PROVIDERS = "providers"
    PROVIDER_STATUS = "provider-status"
    MODEL_LEASE = "model-lease"
    STATUS = "status"
    HEALTH = "health"
    STATIC_FILES = "static-files"


class ContainerKind(StrEnum):
    FRAMEWORK = "framework"
    ROUTER = "router"
    MOUNT = "mount"
    HOST = "host"
    DIRECT_ROUTE = "direct-route"


class HttpMethod(StrEnum):
    GET = "GET"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


class EffectiveRouteSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    registration_id: RouteRegistrationId
    container_kind: ContainerKind
    methods: tuple[HttpMethod, ...]
    matcher: PathMatcherSpec
    endpoint_name: str
    endpoint_module: str
    runtime_endpoint_id: RuntimeEndpointId | None = None
    host: str | None = None


class CompositionManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    routes: tuple[EffectiveRouteSpec, ...]


class RouterCompositionSpec(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, extra="forbid")

    registration_id: RouteRegistrationId
    router: APIRouter


class MountCompositionSpec(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, extra="forbid")

    registration_id: RouteRegistrationId
    path: str
    app: ASGIApp
    routes: tuple[EffectiveRouteSpec, ...] | None = None


class HostCompositionSpec(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, extra="forbid")

    registration_id: RouteRegistrationId
    host: str
    app: ASGIApp
    routes: tuple[EffectiveRouteSpec, ...] | None = None
