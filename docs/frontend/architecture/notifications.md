# Frontend / Architecture / Notifications

Notifications are an app-global frontend domain. They own transient toast
display, session-local notification history, browser/runtime error bridges, and
workflow notification adaptation.

## System Owner

`NotificationSystemProvider` is the app-global lifecycle owner for the notification domain. It composes the notification settings bridge, the
`NotificationProvider` event/history store, the query/API error bridge, the runtime error boundary/listeners, and the notification center. The tree is
mounted outside `<Router>` and outside authenticated route providers, so content rendered by it must not depend on router context or
`UserSettingProvider` directly. Authenticated routes push the backend-backed `notification_settings` setting into this tree through the notification
settings sync component.

`lint:architecture:frontend:notification-preference-usage` enforces the
provider boundary for the notification tree.

## Toasts And History

`NotificationProvider` owns toast display and notification history. It wraps the Sonner event adapter (`features/notifications/sonnerAdapter.tsx`);
the separate `components/ui/sonner.tsx` module owns the rendered Sonner host. No other module renders toasts directly; features call
`notify()`/`reportOperationFailure()` or a hook built on them, and the provider decides whether to show a toast, record a history item, or both.

Every notification has one required kind: `user-message`, `operation-failure`, `runtime-failure`, or `background-degradation`. Feature owners use
`user-message` for intentional user-facing content. Operation owners report failures with a localized operation message and an explicit source;
runtime bridges and background fallback owners use their corresponding closed kinds. The discriminated contract prevents a caller from relying on
level or source alone to imply the event's safety policy.

An operation owner may choose its operation message from a closed map keyed by generated `ErrorCode` constants. The message stays a fixed
translation owned by that page; upstream detail, context, and message text never enter it.

Toast display is a transient side effect; notification history is a separate, session-local, in-memory record of past notification events used by the
notification center and detail view. A dismissed toast does not clear its history entry, and clearing a history entry does not need a visible toast to
still be open. Dismiss and history-clear are independent state transitions.

`useApiErrorHandler` requires its feature source, normalizes the error, and hands it to `NotificationProvider` instead of calling Sonner itself. An
operation event keeps its localized operation message separate from a translated backend or recognized client reason, backend detail, redacted backend
context, and the retryable flag. Only recognized backend error responses contribute backend detail/context; only a recognized client code contributes
a client reason derived again from that code's translation. Generic client `message`, `detail`, `cause`, and context are not copied into operation
events or history. The query error bridge uses the same safe operation builder, so changing the reporting path does not widen the data retention
contract.

The API ErrorResponse validation and notification projection are defined in the
[notification error boundary contract](notification-error-boundary.md). This
keeps the notification domain's display and retention ownership separate from
the API payload's runtime trust boundary.

`types/errors.ts` also owns a frontend-only `ClientErrorCode` vocabulary and `ClientCodedError`, kept separate from the backend-owned `ErrorCode`: it
is never added to `filomesa/domain/errors/codes.py`, OpenAPI, or any generated contract. `ClientCodedError`'s public constructor accepts a recognized
code, an optional internal-diagnostics cause, and an optional readonly diagnostic `context` containing only boolean, numeric, or closed endpoint
values. The `context` is safe history-detail data and is distinct from `cause`, which stays internal-diagnostics data for identity revalidation. Both
`normalizeError` and the final recognized-client adapter boundary pass that context through `redactClientContext`; a direct adapter caller therefore
cannot bypass redaction. Recognized client context is retained in notification history detail but never added to the toast operation message. The
context is omitted when it is not provided, preserving existing callers. `normalizeError` recognizes a `ClientCodedError` by identity (`instanceof`
plus a closed-code check), not by structural duck typing, so a forged plain object cannot be promoted to a trusted client reason. When recognized, its
code's translation becomes the operation event's `reason` field, the same structured slot backend error translations use; `adaptOperationError`
re-verifies the recognized-client-code guard from the `OperationError.cause` before populating `reason`. An unrecognized or raw client error still
reports only the caller's operation message with no `code`/`reason`/`detail`/`context`.

`types/errors.ts` also owns `ClientDetailedError`, a second frontend-thrown error kind for the case `ClientCodedError` deliberately excludes: a
recognized `ErrorCode`/`ClientErrorCode` paired with a dynamic, caller-composed message that is safe to show verbatim (for example a parser's own
syntax-error text folded into "Failed to parse JSON file: ..."). The throw site, not `normalizeError` or the adapter, is responsible for only ever
putting already-safe text in `safeDetail`; this class must never wrap an unvetted upstream message (a raw server body, a third-party SDK payload)
without first stripping anything that must stay internal-only. `normalizeError` and `adaptOperationError` recognize it the same way as
`ClientCodedError` - `instanceof` identity plus an `OperationError.cause` re-check - so a forged plain object cannot be promoted into a trusted
detail. `ChatImportError` (`features/chat/import-export/chatImportError.ts`) is the first consumer: chat import parse/validation failures carry the
real parser or validation message as `safeDetail` instead of losing it to the generic per-code toast text.

The toast body's operation message stays separate from this recognized-code reason by default: a recognized client code only changes `reason`, never
the caller-owned `operationMessage` shown in the toast. `adaptOperationError`'s `resolveOperationMessage` is the single owner of the opposite, opt-in
decision: an operation owner (a query `notify` policy, a mutation `report` policy, or a direct `useApiErrorHandler.handleError` call) can pass the
closed `"client-coded"` value to have a recognized client code's translation become the toast operation message too, instead of the fixed fallback.
There is no boolean or callback form of this opt-in, so a caller cannot smuggle arbitrary text into the toast body through it. Opting in never changes
error classification, retry behavior, or dedupe; it only changes which safe string becomes the operation message for that report. Query metadata
carries this choice as `notificationReasonSpecificOperationMessage`; an unrecognized value invalidates the whole metadata payload the same way other
malformed query metadata does, so a stale or forged value fails closed to no notification rather than being promoted to a reason-specific toast. Title
generation's automatic and manual reporters consume this opt-in through the shared resolver instead of owning a feature-specific translation decision.

Operation and runtime toast bodies contain only their safe event message. Their structured error reason remains in error metadata, while common detail
and context live in the redacted `details` field. These fields remain available from notification history and are never rendered in the Sonner
description. Error and warning toasts use a ten-second duration; success and info events retain the adapter default duration. The `save_error_context`
setting can remove context from history details without changing the safe toast message or the remaining structured fields. Notification history
projects every level through the same detail view model: `message` is always shown, and optional reason, detail, context, retryable, tracking, and
development debug rows are shown only when their corresponding value exists.

Operation deduplication is opt-in through a stable operation scope. An unscoped operation report remains a distinct toast and history item; ownership,
not deduplication, prevents a local reporter and the global query bridge from both reporting the same failure. A scoped key combines the actual
notification source, operation scope, error fingerprint, and a bounded time window, so two different operation owners cannot overwrite each other's
history. Query errors retain their separate query-key and query-scope identity.

API query and infinite-query owners must select one failure policy. `notify` requires a localized operation message, notification source, and optional
dedupe scope. The shared wrapper puts that policy into query metadata, and the app-global query cache bridge reports the final failure once after
retry exhaustion. The operation message is the safe toast message; generic client messages, details, causes, and context never become operation event
fields.

`handled` means an inline error surface, navigation handoff, or another stable operation owner presents the failure. `silent` is reserved for expected
failures with no user impact. Both are notification non-effects, but remain distinct caller intent. There is no default query policy or generic
fallback message: a new API query must choose a policy at the type boundary.

The shared query wrappers own abort-signal delivery, auth recovery, retry classification, retry delay, and notification metadata for both finite and
infinite queries. Production feature code must not call TanStack's `useQuery`, `useInfiniteQuery`, or `useMutation` directly. The frontend
architecture check enforces direct, renamed, and namespace imports while allowing cache operations through `useQueryClient`; only the shared API
wrapper modules own the raw hooks.

Shared API, auth, and settings hooks consume notification behavior through the
shared `NotificationPort` contract. The notifications feature adapts its
provider actions, error handling, chat scope, and settings synchronization to
that port; `NotificationSystemProvider` mounts the adapter. Notification
projection, redaction, and scope lifecycle remain owned by the feature.

API mutation owners must select one failure policy. `report` gives the shared mutation wrapper a localized operation message, notification source, and
an optional operation scope. The wrapper reports that failure locally and marks the mutation as handled for the app-global query cache bridge,
producing one toast and one history event. The operation adapter applies the same backend-only structured-field rule as every other operation report,
so generic client text and causes do not enter the event.

`handled` means a feature-owned visible state, navigation handoff, save-status surface, or separate operation reporter already owns the user impact.
`silent` is reserved for an expected failure with no user impact. Both policies are notification non-effects in the mutation wrapper and cache bridge,
but their different intent remains explicit at the caller. There is no default mutation failure message or compatibility option: adding a mutation
requires choosing one of these policies at the type boundary. A `handled` owner must be attached to the hook-level mutation lifecycle or otherwise
survive feature-observer unmount; an observer-scoped call-site callback alone cannot justify suppressing the app-global bridge.

Chat save failures keep the same split: `NotificationProvider` owns the one-time operation failure notification and history entry, while the chat
save-status surface owns any continuing "not saved" state and retry buttons. The page facade reports automatic dirty-save failures through the
existing error handler with a fixed safe operation message and the `chat-auto-save` dedupe scope. The notification domain must not become the owner of
persistence success/failure decisions, dirty-save snapshots, retry buttons, or revision recovery loops. Toast delivery and notification history are
never evidence that a stream-backed chat action persisted; the chat facade's persisted-action outcome remains the source of truth for save-status
transitions.

Runtime errors observed by the browser are also notification-domain events: React render errors, `window.error`, `unhandledrejection`, resource-load
errors, and query/mutation errors explicitly marked with notification metadata are adapted by app-global owners. These bridges must redact raw client
context, avoid showing raw stack/message content in the toast body, and use dedupe keys so a handled call-site notification and a global bridge do not
report the same failure twice. Backend-only server log errors that never reach the browser are outside this contract.

`useApiErrorHandler.handleError` commonly reports a failure and then the caller rethrows the same error object so its own awaited call also fails (for
example a file-import hook that both notifies and lets the caller block navigation). If nothing catches that rethrow, it surfaces again as a browser
`unhandledrejection` event. `features/notifications/reportedErrorRegistry.ts` closes that gap structurally instead of requiring every such caller to
add a local `try/catch`: `handleError` marks the exact error object it just reported in a `WeakSet`, and the global `unhandledrejection` bridge skips
any reason already present in that registry before adapting it into a second, detail-less runtime-failure toast. The registry only recognizes the
identical object reference `handleError` saw, not a structurally similar error, so it cannot suppress an unrelated failure that happens to carry the
same message.

The workflow notification setting suppresses only workflow `user-message` events. A workflow operation or runtime failure remains visible because
failure reporting is not an optional automation message. Setting bootstrap failures use one deduplicated `background-degradation` event per initial
load episode while keeping the continuing default-setting state at the setting owner.

Query metadata may declare that a session read owns a departure handoff. For that contract, a `404` or generated `error.chat.sessionNotFound` response
is a normal lifecycle result: the query owner invokes the session departure command, and the query error bridge does not create a toast or history
entry for it. This departure rule composes with the query failure policy: another error from the same session read still follows its explicit
`notify`, `handled`, or `silent` policy. The exception is scoped to explicitly marked session reads; it does not make ordinary API 404 responses
silent.

Browser resize delivery loop reports such as `ResizeObserver loop completed with undelivered notifications.` and `ResizeObserver loop limit exceeded`
are not application runtime failures. Virtualized or streaming layouts may trigger them while the browser defers resize observer delivery. The runtime
bridge should suppress these known benign reports before they become toasts or notification-history entries; rendering glitches or broken scroll
behavior should be fixed at the owning UI surface instead of treating the browser report itself as a user-facing error.

## Settings

Notification display and retention behavior are controlled by the `notification_settings` user setting, following the same generated-contract rule as
other settings: the Pydantic model is the source of truth and the frontend consumes the generated TypeScript type. Toast display settings and
history-record settings are separate decisions. `show_success_toasts` and `show_info_toasts` suppress only transient toasts. `record_success_history`
and `record_info_history` opt success/info events into history. Warning and error events are recorded by default, subject to history limits and
context-retention settings.

Notification history bodies are not persisted to the backend or to `localStorage`; only the settings that shape notification behavior are
backend-persisted settings. If local history persistence is added later, it needs a new storage contract, redaction policy, capacity rule, and shared
storage API key before implementation.

## Surfaces

The notification center has two wrappers: an app-global modal and a fixed `/notifications` page. Both render the same notification center content so
filters, details, clear actions, visual treatment, and the test-notification entry point stay one contract. The test-notification UI is frontend-only:
it emits representative notification events through `NotificationProvider` for checking toast, history, common `details`, redaction, and settings
behavior, without adding backend endpoints or durable history. All notification kinds use the shared `details.detail` and `details.context` slots;
error metadata is limited to error-specific values.

The modal uses the named `lg` modal width and owns a bounded list scroll region; the fixed page keeps the same content measure inside the detail page
template and leaves vertical scrolling to the page. The content component receives only the scroll-owner mode, so the two wrappers do not fork
notification rendering or action behavior. Long notification messages and structured details wrap inside the content measure rather than widening the
page or modal.

Workflow `step.notify.user` and other typed notification sources are adapted into the same `NotificationEvent` contract at the page/feature boundary
instead of calling Sonner directly. Notification levels and sources come from the shared closed frontend contract; workflow notifications use its
explicit `info`/`warning`/`error` subset and do not permit `success`. Workflow input is parsed at the untrusted level boundary. An unknown level is
discarded without an `info` fallback, while the workflow executor keeps rejecting invalid step parameters through its existing execution-error path.
See [Chat Notifications](chat/notifications.md) for how chat send-flow failures route through this provider, and [Notification
Steps](../../workflow/json-contract/step-params.md#notification-steps) for the workflow execution-history boundary.

## Occurrence and chat scope

Backend error occurrence fields (`errorId`, available request/action/session identities, timestamp, and allowlisted debug details) are retained only
when they are received in the validated `ErrorResponse`. The notification center may show these fields in expanded details; the toast body remains the
safe operation message. Development debug details are rendered only in a development frontend build and are never synthesized by the frontend.

Chat notifications carry an explicit `ChatNotificationScope` when a chat producer captures one. A missing scope is app-global. The provider owns a
short-lived synchronous registry: temporary scopes can be deactivated or promoted to a validated session scope, and notifications from deactivated
scopes are rejected. Scope cleanup clears history and dismisses owned toasts; it does not clear another chat, global notifications, or saved session
history. Query and mutation bridges consume scope metadata supplied by their producer; they do not derive scope from the URL or current router state.
