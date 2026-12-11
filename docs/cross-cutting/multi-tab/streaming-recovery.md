# Multi-Tab / Streaming And Abort Recovery

Streaming state is tab-local. While a session streams, same-session cross-tab
stale hints do not overwrite stream buffers or optimistic assistant text. New
cross-tab invalidation or reconciliation is deferred until the stream reaches a
terminal state. If an already-started reconciliation settles while a visible
stream is still active, its snapshot is retained as pending presentation for
later safe apply rather than replacing or silently dropping the local stream
state.

Persisted stream start goes through the revision coordinator (module
`frontend/src/features/chat/sessions/chatSaveCoordinator.ts`). It owns queued
history-revision recovery, expected-revision selection, and opening the stream.
Stream metadata returned by the backend is the stream-time revision commit
source for a stream that finishes on its own. An explicit stop response with
`terminal-complete` status supplies the terminal settlement envelope used to
commit the revision baton. That envelope includes the durable action kind,
selected-message field, and committed revision; the selected-message field may
be empty when the terminal result has no partial message to save. Saved proof
is a separate decision: the stop outcome consumer must check
`terminal_result.partial is true` and require the selected message identity
before reporting a stopped partial as saved. A typed pending response keeps the
durable stop in progress, clears local revision authority, and requires later
runtime-history reconciliation. When that reconciliation settles a stopped
partial, its action settlement proof, not the revision baton alone, is the
save-status recovery source; runtime history surfaces this same action
settlement field for every durable terminal cause (success, fallback, expiry),
so a recovery consumer must still check `terminal_result.partial is true`
rather than treat the field's presence as stop-partial proof by itself. A
commit-partial abort with no stop
request (e.g. a client disconnect) still has no response to read a revision
from, so the history-refetch recovery registration remains part of the same
session gate for that case; later persisted mutations must not slip through
with the stale revision.

A recovery that stops without a settled accepted apply (stale rejection, owner
cancellation, or hiding the tab) leaves the gate closed and is restarted by
the existing triggers described in [Chat Revision
Ownership](chat-revision.md), not by a dedicated retry mechanism. Another tab's
generation ending clears its hint but does not by itself reopen the gate; the
next accepted settled apply does.

Stream terminal handling has one terminal action owner. Provider or transport
failure, pre-start persistence failure, persistence conflict after generated
content, commit-partial abort, and discard-partial abort are classified before
side effects run. The terminal action decides together whether to remove the
optimistic assistant, preserve or finalize partial text, build workflow payload,
emit user-visible error, clear stream buffers, signal generation finalization,
and register revision recovery.

For successful persisted stream terminals, terminal metadata is a completion
and saved-proof input, not graph apply authority. The originating tab schedules
runtime-history reconciliation and waits for a settled snapshot before applying
canonical graph state. [Save Status](../../frontend/architecture/chat/save-status.md)
owns persisted-step proof, while [Runtime UI](../../frontend/architecture/chat/runtime-ui.md)
owns visible tree continuity, branch projection, and same-tab terminal
selection. The durable settled apply handoff is owned by [Frontend
Reconciliation](../durable-settlement-runtime/frontend-reconciliation.md).
Cross-tab latest-leaf hints remain loss-tolerant convergence hints and do not
become terminal selection proof.

`SESSION_REVISION_CONFLICT` after generated content is not a provider failure.
The generated text must not be silently discarded. The terminal action preserves
the partial assistant payload, finalizes chat state as non-streaming, cleans up
stream buffers, emits the finalized signal, and connects the result to dirty
snapshot or recovery state.

Ordinary generation errors also keep validated partial answer and reasoning in
the current page. If same-tab settled history cannot prove that the originating
action preserved that content on its selected branch, the existing pending
presentation owner holds the canonical snapshot for explicit Apply. This local
handoff does not commit revision or reopen the mutation gate; protocol failures
retain their fail-closed deletion behavior.

Revision recovery failure is intentionally mutation-blocking. The frontend does
not run an unbounded background retry loop after a failed history or session
metadata canonical revision read. The revision coordinator keeps the session revision unknown and
prevents later persisted mutations from reaching the backend with stale
`expected_revision`. The chat facade preserves local partial or dirty state that
it already owns, and the next explicit save/send/stream action, route-entry
recovery, focus recovery, or normal history refetch may retry the canonical read
before a new persisted mutation proceeds.

Cross-instance stream ownership is durable. A control frame identifies the
action to one tab, while the database action and settlement header remain
authoritative across workers and restarts. Cross-tab events only trigger
versioned runtime-history reconciliation; tabs never copy another tab's
optimistic buffer or infer settlement from event arrival. Only a validated
settled snapshot grants apply capability. Active or unstable state carries
retry timing without messages.

A backend process-local stream registry signal is a latency hint, never the
proof a Stop or reconciliation decision relies on. The durable action and
settlement rows are the only authoritative source: a Stop requester and the
stream's owning process are not required to share a registry instance, and a
registry entry that is never resolved (owning process lost) does not block
convergence, because a later Stop poll or reconciler observes the same
database state directly. Real-database acceptance for cross-instance Stop,
response/process loss, and lease/session-delete races lives in
`tests/integration/test_stop_cross_instance_convergence.py` and
`tests/integration/test_durable_action_session_delete_race.py`.

## Stop Result Vocabulary And Ownership

The Stop response has three named outcomes, and the Stop caller must preserve
their distinct ownership and recovery semantics:

- `terminal-complete`: durable partial settlement is complete. The terminal
  action consumes its settlement proof and the frontend streaming owner
  finalizes local state; canonical history remains the source for tree apply.
- `stop-pending`: the durable stop is still in progress. The frontend keeps
  later persisted mutations blocked and hands the session to bounded runtime
  history reconciliation; pending is not local completion.
- `terminal-session-deleted`: the session was deleted after the stop request.
  The Stop caller uses the session-departure owner to reconcile away from the
  deleted route and does not recreate the session.

The tab-local terminal action and Stop state machine are owned by
[Streaming](../../frontend/architecture/chat/streaming.md). Durable Stop
settlement and the session-departure handoff are owned by [Stop And Stream
Process](../durable-settlement-runtime/stop-and-stream-process.md), while the
bounded pending reconciliation and its terminal handoff are owned by
[Frontend Reconciliation](../durable-settlement-runtime/frontend-reconciliation.md).

## Public Runtime Route Ownership

Public runtime route composition is not owned by this streaming document. The
durable runtime [contract version](../durable-settlement-runtime/runtime-contract-version.md)
and [write epoch](../durable-settlement-runtime/runtime-write-epoch.md)
documents own the public route and protected-write boundaries. The
[route-composition check](../../../scripts/lint/py/architecture/check_route_composition.py)
and its checked fixtures enforce the composition surface; they do not grant
stream, recovery, operator, or database-epoch authority.

The user-visible save surface is also delegated: [Save Status](../../frontend/architecture/chat/save-status.md)
owns persisted-action proof and recovery classification, [Runtime UI](../../frontend/architecture/chat/runtime-ui.md)
owns visible continuity, and [Notifications](../../frontend/architecture/notifications.md)
owns one-time user-facing failure reporting. Durable Stop settlement remains
owned by [Stop And Stream Process](../durable-settlement-runtime/stop-and-stream-process.md).

```mermaid
flowchart TD
    Start[Persisted stream start] --> Queue[Enter revision coordinator queue]
    Queue --> Revision{Known expected revision?}
    Revision -- no --> Recover[Recover history revision]
    Recover --> Revision
    Revision -- yes --> Open[Open stream with expected revision]
    Open --> Metadata{Backend returns\nstream metadata?}
    Metadata -- yes --> Commit[Commit revision from metadata]
    Metadata -- no --> Terminal[Classify terminal action]
    Commit --> Terminal
    Terminal --> Decision{Terminal outcome}
    Decision --> Finalize[Finalize chat state and clear stream buffers]
    Decision --> Preserve[Preserve or finalize partial assistant text]
    Decision --> RecoveryState[Register revision recovery when needed]
    RecoveryState --> Stop[Block later persisted mutations until recovery]
```
