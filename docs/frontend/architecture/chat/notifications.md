# Notifications

This document owns chat-specific notification routing and the handoff to the
app-global notification owner. See [Notifications](../notifications.md) for the
provider's app-wide responsibilities.

## Chat Failure Surfaces

Chat send-flow failures use one user-facing failure surface: the app-global
`NotificationProvider` emits the toast notification and records it in
notification history. `ChatMessageListSection` does not render a fixed failure
header. The feature-level chat facade exposes `error` state for activity and
stream lifecycle handling, but it must not render or toast a second failure.
Page-level effects select the localized chat or workflow operation message and
hand the structured error to `NotificationProvider`. The page owner selects the
chat operation message from a closed map keyed by generated `ErrorCode`
constants; codes outside the map, errors without a code, and workflow failures
keep the generic message. Messages are fixed translations and never interpolate
upstream detail or context. Giving another code a dedicated message means adding
one map entry and one translation. Stream terminal actions
own only the error-state/callback handoff and must not emit a second toast. Do
not introduce feature-specific toast wrappers; route new chat notifications
through this page-level handoff.

Raw stream, workflow, and JavaScript error text is not a notification message
or history detail. A recognized backend response may retain its translated
reason, detail, and redacted context in notification history, while the toast
uses the page owner's localized operation message. Workflow user messages and
workflow failures remain different kinds: the workflow notification setting
may suppress the former but never the latter.

Malformed SSE data follows the same ownership split. The transport parser owns
protocol validation and raises a safe failure without notification side
effects. The stream terminal action removes the optimistic assistant and hands
error state to the page exactly once; it does not report independently. The
page-level operation reporter remains the only owner that creates the chat
toast and history item, and neither surface may retain the malformed payload or
raw parser text.

Chat save failures keep the same split: `NotificationProvider` owns the
one-time operation failure notification and history entry, while the chat
save-status surface owns any continuing "not saved" state and retry action. The
page facade reports dirty-save failures with the fixed
`chat.save.failedRetryable` message, `chat` source, and `chat-auto-save` dedupe
scope; backend code, detail, and context remain available in notification
history through the existing adapter. Toast delivery and notification history
are never evidence that a stream-backed chat action persisted.

Session history and session metadata reads have a separate terminal contract.
When either read returns a session-gone response (`404` or the generated
`error.chat.sessionNotFound` code), the query hands the session ID to the chat
departure owner. That owner clears session-scoped state and leaves the deleted
route; the app-global query error bridge suppresses the expected lifecycle
result when the query declares the session-read departure policy. A normal
error from another query, or an ordinary chat operation failure, still follows
the global notification policy.

## Chat scope lifecycle

The chat page captures one opaque `ChatNotificationScopeId` for each temporary
chat instance and uses the validated `SessionId` for a saved chat. The capture
is passed through notification metadata at operation start, so delayed API,
query, mutation, stream, attachment, workflow, and autosave failures retain
their originating scope without consulting the current URL.

Explicit temporary-chat reset or departure deactivates the scope before
clearing its history and dismissing its toasts. A successful temporary-chat
save promotes its scope to the returned session identity before cache updates
or navigation. Save failure keeps the temporary scope. A late event from a
deactivated scope is ignored, while a promoted scope remains available under
the saved session identity.
