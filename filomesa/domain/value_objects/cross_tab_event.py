"""Cross-tab browser event vocabulary value objects."""

from enum import StrEnum


class CrossTabEventType(StrEnum):
    """Cross-tab event type. Frontend-only wire vocabulary, not exposed by any API schema."""

    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    AUTH_REFRESHED = "auth.refreshed"
    CHAT_SESSION_CHANGED = "chat.session.changed"
    CHAT_SESSION_DELETED = "chat.session.deleted"
    CHAT_SESSION_GENERATION_STATE = "chat.session.generation-state"
    MODEL_LEASES_CHANGED = "model.leases.changed"
    SETTINGS_CHANGED = "settings.changed"


class ChatSessionChangedMutation(StrEnum):
    """Mutation kind carried by a chat.session.changed cross-tab event payload."""

    IMPORTED = "imported"
    MESSAGE_DELETED = "message-deleted"
    SAVED = "saved"
    TITLE_UPDATED = "title-updated"


class ChatSessionGenerationPhase(StrEnum):
    """Phase carried by a chat.session.generation-state cross-tab event payload.

    Lossy display-hint vocabulary: started opens an episode, heartbeat keeps it
    alive, ended closes it. Episodes are matched by their episode identity, and
    losing any phase never blocks canonical convergence.
    """

    STARTED = "started"
    HEARTBEAT = "heartbeat"
    ENDED = "ended"
