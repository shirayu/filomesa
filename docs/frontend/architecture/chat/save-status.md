# Save Status

This document owns existing-session save status, saved-state proof, and recovery
failure classification. The revision coordinator is covered by
[Persistence](persistence.md), and stream terminal behavior is covered by
[Streaming](streaming.md).

## Existing-Session Save Status

Existing-session save status follows the typed outcome of the originating chat
action, not the Promise settlement shape or notification side effects.
Stream-backed actions such as send, regenerate, resend, continuation, and
edit-submit convert stream terminal state plus persisted-step evidence into a
persisted-action outcome before the page facade updates save status. A finished
stream is not by itself a saved-state proof; only outcomes with backend
persistence evidence may show the transient saved state.

Saved-state proof does not prove visible-state correctness. When an action
changes the message tree, the save-status adapter may only say whether the
required persisted steps were proven for the current session and targets.
Runtime UI owners still have to keep the saved result visible in the current tab
without reload. A test that asserts only `saved` can miss a branch, active ID,
or stream-finalization regression; those assertions belong to the runtime UI or
stream tests that exercise the same action.

That evidence is a typed value carrying the source, session, revision, persisted
step, and any required target identifiers. Saved-state proof requires step
coverage, current session evidence, and action target binding: generated backend
persisted step kinds are mapped by the action-specific outcome owner, and the
page adapter marks saved only when every required UI action step has matching
evidence for the current session and the backend returned `message_id` or
`deleted_source_message_id` matches the target that action reserved or saved.
An optimistic or action target ID is an expected target, not proof by itself.
The proof is the backend returned target evidence matching that expectation.

Normal send needs separate user-message and assistant-message persisted proofs;
resend and edit-submit combine their message-save proof with assistant
persistence; source-delete continuation also requires backend-confirmed deleted
source evidence. Stop commit-partial actions use backend action settlement
proof: a terminal stop response may carry it directly, and runtime-history
recovery may carry the same proof after an earlier pending stop.

A failed generation is saved only when its stream carried the same step evidence;
the generation error stays visible separately. A failed continuation keeps its
source, so it needs no deleted-source evidence. Regeneration reports its failure
by exception and conservatively stays unsaved until a later proof.

Save-only message actions use the `MESSAGE_SAVE` step and require a unique
canonical saved-message identity plus the response session revision. The
session identity comes from the save response for new-session promotion, so
save status must not depend on a stale pre-save `currentSessionId` closure.

Runtime history's `action_settlement` field is present for every durable
terminal settlement with a backend-owned cause (see
[Runtime History](../../../cross-cutting/durable-settlement-runtime/runtime-history.md#durable-action-settlement-cause)),
not only stop outcomes. Its mere presence is therefore never Stop-partial saved proof by itself: the classifier
must additionally require `terminal_result.partial is true` and must bind the
selected message to the aborted assistant or continuation partial before
treating it as saved. The proof must identify the durable action kind, carry
the committed revision, and satisfy that partial + selection check. A pending
stop response, a complete response without a `partial: true` settlement, and a
settled runtime-history response without action settlement proof are not saved
proof. The classifier consumes only the action's identity and its own
`terminal_result.partial` value; it does not infer save status from `origin`,
fetch trigger, or any other field on the settlement or its wrapping response.
Backend mutation policy metadata such as mutation id, conflict policy, caller
kind, or replay status may be present for diagnostics, but the frontend
save-status classifier must not branch on those fields. Canonical revision
baton evidence is a recovery source, not saved proof.

Failure-as-value, validation rejection, no-op preconditions, partial evidence,
wrong-step evidence, wrong-target evidence, and aborted actions must not clear
an existing not-saved state. The save-status adapter owns conversion from
persisted-action outcome to UI state, and the save-status transition owner owns
the delayed saved-to-idle transition. Older timers must not overwrite a newer
`unsaved`, `error`, or `offline` state.

For a new ordinary chat without a session, an error-finalized partial may flow
through the existing autosave because finalization changed the saveable message
tree. That save persists received content without a new partial/error marker;
preserve received generation metadata and keep `generation_result` null when
none was received. The error workflow and local error status remain errors, and
only backend save evidence may show saved. Temp chats remain outside this
autosave path.

Canonical recovery progress is separate from save proof. The Composer may show
the read-only recovery-in-progress status while the session mutation gate is
closed, but that status does not claim persistence success, commit a revision,
or reopen the gate. Draft and attachment state remains owned by the Composer
until click-time admission succeeds.

## Recovery Failure Classification

Recovery failures are classified by the owner that can safely respond:

| recovery failure | owner | policy |
| --- | --- | --- |
| Transient network, offline, timeout, or server failure | Chat facade and existing query/request retry surfaces | Preserve local chat state and block stale persisted mutation. Do not auto-loop in the coordinator. A later user action or normal canonical refetch may retry recovery. |
| Auth-required or forbidden response | Auth lifecycle owner | Treat as auth recovery/logout/navigation work, not a chat retry. The coordinator keeps the session revision unknown. |
| Session deleted or not found | Route/navigation owner with chat facade cleanup | Leave the deleted session route or reconcile from canonical state. Do not resurrect the session from local messages. |
| Validation, conflict, or malformed recovery response | Chat facade error surface and backend contract owner | Surface as an operation failure and keep stale mutation blocked. Do not retry automatically unless the source contract is fixed. |

Global notifications may report the originating chat operation failure through
`NotificationProvider`, but they are not success or failure evidence for
persistence and the coordinator does not emit user-facing notifications
directly. The page facade reports automatic dirty-save failures through the
existing error handler using the fixed `chat.save.failedRetryable` operation
message and `chat-auto-save` dedupe scope. A save-specific retry button belongs
to the dirty-save surface, stream partial recovery belongs to the stream
terminal action/chat facade, auth failures belong to the auth lifecycle owner,
and deleted-session navigation belongs to route or page effects.
