# Streaming

This document owns tab-local chat streaming state, persisted stream metadata,
partial recovery, and terminal action handling. Revision commit sources are
defined in [Persistence](persistence.md), and saved/unsaved UI proof is defined
in [Save Status](save-status.md).

## Streaming State

Streaming state is tab-local. While a session is streaming, cross-tab stale
hints for that same session must not overwrite stream buffers or optimistic
assistant text. The chat facade owns deferred invalidation, revision recovery,
and delete reconciliation after the stream reaches a terminal state. Persisted
stream start, returned session revision metadata, and commit-partial abort/stop
recovery must connect through the revision coordinator gateway.

The stream owner also publishes a local stream episode's begin and terminal
edges (covering normal completion, abort, stop, and failure) to a
session-scoped lifecycle so the visible-tab recovery probe can tell its own
tab's in-flight stream apart from a genuine cross-tab or conflict close; see
[Persisted mutation gate](persistence.md#persisted-mutation-gate) for why
that distinction exists.

Provider reasoning tags are normalized by the backend before the frontend
receives stream deltas. The frontend consumes `content` and
`reasoning_content` directly and keeps only continuation-prefix overlap
handling; saved-message rendering does not reinterpret provider tags.

The chat facade replaces model-loading state with each typed SSE event and
clears it when provider output or stream termination arrives. The indicator
uses a locale-owned fixed label and may append the structured queue position;
it never renders upstream loading text.

The chat facade protects the selected model with a runtime lease for each
send, regenerate, resend, and continue operation. Operations in the same tab
share that model's lease, and ending one operation cannot release protection
still needed by another operation or by the user's explicit keep-alive lock.
An explicit unlock releases the current tab's lease and suppresses reacquisition
for operations already running; a later operation requests a new lease. Lease
acquisition failure is reported through the normal chat error notification and
the send continues without unload protection. Chat sends do not start a stopped
model as part of lease acquisition.

### Stop completion contract

Stopping a persisted stream is a request/response contract, not a local fetch
cancellation. The frontend must not treat a stream as stopped until the backend
stop/finalize API responds; local fetch/reader closure is not itself a
completion signal, because it can race ahead of the backend's own commit. The
stop request state machine (`idle`/`stopping`/`stop-failed`/`stopped`) is a
distinct axis from the stream's own loading state: Send must stay hidden while
a stop request is outstanding even if the underlying stream fetch has already
closed, and a failed stop must keep the same target pinned so a retry re-issues
against the stream that was actually being stopped, not whatever the live
stream state happens to be by then.

The stop API returns a terminal settlement only after the partial and settlement
proof commit. A complete settlement carries the durable action kind, committed
revision, and selected message identity needed for frontend save-status proof
reconciliation. It may instead return terminal session deletion or a typed
pending result when the bounded request wait ends. Pending retains the durable
stop intent and supplies the backend retry deadline plus
`minimum_retry_after_ms`. The delay is a non-negative millisecond ceiling
calculated against the backend database clock at response time; frontend code
must use it as received rather than recomputing the absolute deadline from
browser wall clock. Pending is not local completion and must leave later
persisted mutations blocked until canonical recovery provides a fresh revision.
See [Save Status](save-status.md) for how settlement evidence is classified
as saved proof. See
[Repository Persistence](../../../backend/architecture/repository_persistence.md) for the cross-instance
ownership contract and
[Stop And Stream Process](../../../cross-cutting/durable-settlement-runtime/stop-and-stream-process.md)
for the durable runtime Stop owner boundary.

Stream metadata may carry backend step-keyed persistence evidence. Chat UI code
must consume that evidence through the generated API contract types and
constants, including semantic ID and revision brands. It can use required step
evidence, current-session evidence, and action target binding to derive
saved/unsaved outcomes and commit the returned revision baton, but it must not
branch on backend policy IDs or conflict-policy details. The backend owns
whether a persistence attempt is a normal success, an idempotent replay, or a
conflict; the frontend owns how proven steps map to visible save status and
local reconciliation.

## Stream Terminal Handling

Stream terminal handling must classify failures into a terminal action before
deciding whether to remove the optimistic assistant message, finalize a partial
assistant payload, build workflow payload, recover the session revision, or emit
an error notification. The terminal action owns those side effects together so
chat state finalization cannot drift from workflow final-state construction.
When the terminal action preserves generated content, visible success also
requires the finalized assistant to remain on the active branch as
non-streaming, even if canonical persistence metadata or a history refetch later
replaces its optimistic id.

| terminal classification | chat-state contract |
| --- | --- |
| Unsaved provider/transport/model failure after validated answer or reasoning | Finalizes received content as non-streaming, keeps error status and the existing notification, and passes the same partial payload to `stream_finished`. A continuation prefix alone is not generated content. |
| Provider failure the backend saved, with or without output | Replaces the optimistic assistant with the saved message and reconciles history, as after success, while keeping error status and the existing notification. A later Stop or transport error does not reclassify it; discard-partial departure still discards the local answer. |
| Provider/transport failure after the stream started in a chat without a session, with or without output | Finalizes the answer with a `client_reported` failure, because this page holds the only record; the ordinary first save carries it. A request rejected before streaming is not a failed generation and leaves no answer. |
| Unsaved provider/transport failure before recoverable content | May remove the optimistic assistant message. |
| Malformed non-empty SSE data, before or after generated content | Terminates as a protocol failure and removes the optimistic assistant message without building a workflow message or registering revision recovery. |
| Commit-partial abort via the stop API | Preserves the partial payload; the stop API response itself is the completion signal (see Stop completion contract above), so no separate revision-recovery registration is needed for this path. |
| Commit-partial abort via client disconnect (no stop request, e.g. tab closed) | Preserves the partial payload and may register revision recovery, since there is no stop API response to observe. |
| Discard-partial abort | Does not expand the revision recovery contract. |
| `SESSION_REVISION_CONFLICT` after generated content | Preserves generated text, finalizes the assistant as non-streaming, clears stream buffers, emits generation finalization, and provides a partial assistant payload for recovery. |

A persisted session learns that a failure was saved only from the persistence
metadata sent before the error frame, which also carries the new revision; that
metadata is the save proof for save status. Without it, the rules below apply.

An unsaved provider or transport error retains validated answer and reasoning
received before failure in the current page. The error status and workflow
terminal remain errors; retained content does not prove a successful or
persisted generation. Malformed SSE, explicit Stop, and discard-partial
departure keep their separate terminal policies. If settled history cannot
prove that this same action preserved the partial on the selected branch, the
page keeps the visible partial and routes history to the pending-update owner
until explicit Apply passes its identity and unsafe-state checks.

A retained failed partial may converge automatically to the same action's
canonical answer when session, message, parent edge, and selected branch still
match and the received text and reasoning remain prefixes of the corresponding
ordered canonical parts. Local stream part IDs are not persistence identities;
backend part IDs may differ. This convergence loads the canonical graph before
committing revision or clearing retained protection; local-canonical and
title-only shortcuts cannot substitute for that load. Streaming, inline drafts,
dirty saves, and persisted mutations still make replacement unsafe. A snapshot
that cannot prove preservation stays pending for explicit Apply.

`SESSION_REVISION_CONFLICT` after generated content is a persistence conflict
after content, not a provider failure: it must preserve the generated text,
finalize the assistant message as non-streaming, clear stream buffers, emit the
generation-finalized signal, and provide a partial assistant payload for
recovery rather than silently discarding it.

The send and continuation SSE transport accepts a post-start application
failure as a structured `StreamingErrorData` frame followed by one `[DONE]`.
This terminal projection is owned by the presentation stream adapter; provider
error frames and their existing terminal marker pass through unchanged, and the
already-committed HTTP status is not changed.

The SSE transport boundary must fail closed when a non-empty `data:` field is
not valid JSON. The parser raises a safe typed protocol failure and retains the
parse cause only for diagnostics; it does not copy the malformed payload into
visible error state or notification data. Empty `data:` fields, comments,
non-data fields, blank lines, valid JSON split across reads, and the `[DONE]`
sentinel retain their normal framing behavior. Automatic reconnect or resume
is not part of this terminal contract.

```mermaid
flowchart TD
    Failure[Stream failure or abort] --> Classify[Classify terminal action]
    Classify --> SideEffects[Run chat, workflow, notification,\nand revision-recovery effects together]
    SideEffects --> Final[Finalize chat state]
    SideEffects --> Workflow[Build workflow final payload when needed]
    SideEffects --> Recovery[Register revision recovery when needed]
```
