"""Chat use cases."""
# lint: compat-export-ok - usecase package API; presentation layer imports multiple use cases per feature at once

from .chat_completion import ChatCompletionUseCase, ChatCompletionUseCaseRequest, ChatCompletionUseCaseResponse
from .continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
    ContinueAssistantMessageUseCaseResponse,
)
from .list_model_catalog import (
    ListModelCatalogUseCase,
    ListModelCatalogUseCaseRequest,
    ListModelCatalogUseCaseResponse,
)
from .list_models import ListModelsUseCase, ListModelsUseCaseRequest, ListModelsUseCaseResponse
from .load_model import LoadModelUseCase, LoadModelUseCaseRequest, LoadModelUseCaseResponse
from .model_annotation_copy import (
    CopyModelAnnotationUseCase,
    CopyModelAnnotationUseCaseRequest,
    CopyModelAnnotationUseCaseResponse,
)
from .send_chat_message import (
    SendChatMessageUseCase,
    SendChatMessageUseCaseRequest,
    SendChatMessageUseCaseResponse,
)
from .stream_running_models import (
    StreamRunningModelsUseCase,
    StreamRunningModelsUseCaseRequest,
    StreamRunningModelsUseCaseResponse,
)
from .unload_model import UnloadModelUseCase, UnloadModelUseCaseRequest, UnloadModelUseCaseResponse
from .update_chat_session_title import (
    UpdateChatSessionTitleUseCase,
    UpdateChatSessionTitleUseCaseRequest,
    UpdateChatSessionTitleUseCaseResponse,
)

__all__ = [
    "ListModelsUseCase",
    "ListModelsUseCaseRequest",
    "ListModelsUseCaseResponse",
    "ListModelCatalogUseCase",
    "ListModelCatalogUseCaseRequest",
    "ListModelCatalogUseCaseResponse",
    "ChatCompletionUseCase",
    "ChatCompletionUseCaseRequest",
    "ChatCompletionUseCaseResponse",
    "ContinueAssistantMessageUseCase",
    "ContinueAssistantMessageUseCaseRequest",
    "ContinueAssistantMessageUseCaseResponse",
    "SendChatMessageUseCase",
    "SendChatMessageUseCaseRequest",
    "SendChatMessageUseCaseResponse",
    "UpdateChatSessionTitleUseCase",
    "UpdateChatSessionTitleUseCaseRequest",
    "UpdateChatSessionTitleUseCaseResponse",
    "StreamRunningModelsUseCase",
    "StreamRunningModelsUseCaseRequest",
    "StreamRunningModelsUseCaseResponse",
    "LoadModelUseCase",
    "LoadModelUseCaseRequest",
    "LoadModelUseCaseResponse",
    "UnloadModelUseCase",
    "UnloadModelUseCaseRequest",
    "UnloadModelUseCaseResponse",
    "CopyModelAnnotationUseCase",
    "CopyModelAnnotationUseCaseRequest",
    "CopyModelAnnotationUseCaseResponse",
]
