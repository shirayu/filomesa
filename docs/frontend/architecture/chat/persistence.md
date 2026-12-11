# Persistence

This document owns chat persistence, revision coordination, cross-tab
invalidation, and mutation recovery gates. Stream-specific state is covered by
[Streaming](streaming.md), and saved/unsaved UI proof is covered by
[Save Status](save-status.md).

## Canonical Ownership

The frontend may maintain optimistic or draft state for responsiveness, but the
backend owns persisted sessions, messages, media references, generation records,
and execution history. After save or stream finalization, reconcile UI state with
the backend contract rather than preserving a parallel shape.

Backend canonical ownership does not by itself define current-tab visible
completion. A mutation can be persisted while the runtime UI still has to keep
the resulting branch, generated assistant, active ID, and terminal state visible
without reload. Conversely, optimistic or partial UI state can be visible before
it is proven saved. Persistence owners provide canonical state and saved proof;
runtime UI and stream owners decide how that proof updates the current visible
tree without losing newer local intent.

Cross-tab chat events are runtime hints, not an alternate persistence source.
Persisted session and message state remains backend canonical; a
`chat.session.changed` or `chat.session.deleted` event may only mark targeted
chat queries stale, refetch them, or move the active route away from a deleted
session. Tabs that miss an event must still recover through route entry, window
focus, API responses, or normal query stale/refetch behavior. A cross-tab event
is a summary hint or an explicit trigger for the reconciliation facade below,
never proof of canonical apply by itself: the event only causes a query to be
marked stale or refetched, and the resulting settled runtime history payload
still has to pass through the same facade, revision commit, and mutation-gate
ownership as any other trigger reason before it is treated as applied.

Canonical refetch after a cross-tab hint, focus recovery, or route entry must
enter through the chat facade or page effect that owns reconciliation. The
refetch may apply immediately to a clean view, may update matching just-finished
records, or may be deferred behind in-flight streaming and mutation gates. It
must not become a broad cache overwrite that erases a newer local branch, stream
buffer, dirty snapshot, or visible result from the originating tab.

The mounted chat page owns lifecycle recovery for its active persisted session.
Returning from hidden state or regaining window focus while visible requests one
targeted reconciliation with the `visible` reason. Temporary chats, routes
without an active persisted session, and session state that no longer matches
the route are non-effects. Closely spaced lifecycle signals coalesce through the
same session-scoped query and reconciliation owners. While visible, this owner periodically probes the backend comparison identity without committing canonical state.
A mismatch, unsettled state, or unknown local identity closes the existing mutation gate, whose listener starts full reconciliation. The scheduler stays single-flight until handoff settles; lifecycle cancellation makes late results non-effects.

### Reconciliation ownership boundary

Runtime history reconciliation for an existing session has three distinct
owners, and each stays inside its own boundary rather than absorbing the
others' responsibility. See
[Runtime History](../../../cross-cutting/durable-settlement-runtime/runtime-history.md)
and [Frontend Reconciliation](../../../cross-cutting/durable-settlement-runtime/frontend-reconciliation.md):

- The reconciliation facade owns the retry episode, trigger priority,
  acknowledgment, and upgrade-required deduplication for one session at a
  time. It classifies each transport attempt into a closed outcome (settled,
  a typed terminal handoff, a deduplicated upgrade report, or owner
  cancellation) and hands the settled payload to its caller; it does not itself commit tree, selection, or revision state.
- The chat page effect that syncs session history owns committing that
  settled payload into the visible tree, active selection, and revision, or
  handing it to the pending-presentation snapshot when the safety gate defers
  to explicit user apply, through the exact acknowledgment contract owned by
  [Frontend Reconciliation](../../../cross-cutting/durable-settlement-runtime/frontend-reconciliation.md#apply-acknowledgment).
  It is the only place a facade result becomes canonical state, and what a
  late or aborted result must fail to reach. A same-clock (identical revision
  and settlement generation) but different-selection identity is a contract
  failure that terminal-handoffs, never a stale non-effect or accepted transition.
- The persisted mutation gate (see Revision Coordinator below) owns blocking
  further persisted mutations and stream starts once an upgrade-required
  handoff has been reported for the running runtime contract version. The
  gate closes on the first report for a version and stays closed on later
  duplicate reports for that same version; it does not reopen until a
  runtime upgrade actually resolves the mismatch.

A late transport or cache result that arrives after the facade has moved on
(stop, tab departure, unmount, visibility loss, a new stream, or an
upgrade-required handoff) is rejected inside the facade by generation and
ownership before it can reach the tree/selection/revision commit owner or the
mutation gate; none of those downstream owners observe it.

Canonical chat history apply is owned by runtime history, not by portable
export, display queries, comparison probes, or runtime hints. Those surfaces may
route or trigger reconciliation, but only a validated settled runtime history
payload may enter frontend apply or revision commit paths.

Portable export remains a read-only frontend projection. It retrieves the
canonical portable document through explicit ascending pages until the terminal
page, retaining the first page's metadata and rejecting later session identity
or revision drift. Each portable document reports `total_count` for the
active-path-filtered message set before page slicing. When the saved chat setting `chat_export_scope` is
`active_path`, the export owner filters that complete document to the
click-time active leaf's root-to-leaf path before serialization; it does not
become an owner of runtime-history apply or active-selection persistence.

The persisted session-history sync identity is a typed tuple of session,
revision, settlement generation, and the generated runtime `selection`
(`empty` or `selected-leaf(message_id)`). Message serialization, fingerprints,
whole-message JSON, and latest-leaf projections are excluded. Revision orders
committed session metadata while settlement generation orders settled runtime
snapshots; both are required before apply. The generated
`RuntimeHistorySettledResponse` remains a required nested query payload, so a
missing runtime field is a boundary failure rather than an optional identity
value.

For stream-backed actions that first persist a user message, such as
edit-and-submit and resend, the user-message save response is the source of
canonical user message identity and saved proof for the next stream request. It
does not by itself authorize replacing the originating tab's chat history cache
with only the saved user-message snapshot while the assistant stream is still
pending. Same-tab history replacement must wait for the stream terminal state or
another owner that can preserve the active branch, stream buffers, and generated
assistant visibility.

The practical failure mode is that a correct save response can still create an
incorrect visible tree if it is applied by the wrong owner. Save-only actions may
replace history with the saved canonical snapshot because the save response is
the terminal user-visible result. Stream-backed actions must treat that snapshot
as an input to the stream owner instead: it replaces the outgoing user message
identity, but the assistant placeholder, stream buffer, active branch, and final
assistant result remain owned by the streaming lifecycle. Regression tests for
these actions should assert both the persisted request identity and the
post-stream visible branch, not only the save response or `saved` status.

This ownership split is a declared contract, not a default: the user-message
save helper requires callers to state the same-tab history replacement
ownership through a closed vocabulary (save-only terminal result vs stream
request input). Only the save-only terminal declaration may invoke the
canonical history sync owner, so a stream-backed call site cannot regain broad
history replacement by omitting an option.

Stream terminal metadata is not a canonical graph projection. Fields such as
the persisted assistant ID, parent ID, continuation source, deleted source, and
stream revision may update action-local saved proof and stream buffers, but
they do not by themselves replace optimistic message IDs or prove the final
tree, selected leaf, sibling set, or visible branch. After a stream-backed
persisted action reaches terminal state, the same tab triggers runtime-history
reconciliation with the `mutation-completion` reason. Canonical convergence is
applied only after the settled payload has passed the reconciliation facade and
the page history commit owner.

### Non-generating message saves

A non-generating chat submission is a save-only persisted action. It uses the
existing session save boundary and revision coordinator, then applies the
canonical message returned by that mutation as the terminal visible result. A
new non-temporary chat promotes the returned session identity before later
persisted sends; a failed save leaves the optimistic message unsaved and does
not make its temporary identity eligible as a later persisted parent.

After a successful save, the canonical message is the direct parent of the
next response-generating user message. The backend constructs provider history
by following the persisted parent graph, so a valid parent may be any message
role in the same session, including a non-generating user, assistant, or
system message. Missing, cross-session, and temporary parents are rejected.
Non-generating user submissions do not emit the
`user_message_submitted` workflow trigger; extending that trigger is a
separate contract.

### Editing with active descendants

Message editing remains sibling-only by default. The Save options menu can
immediately save an edit while keeping follow-up messages; the inline editor
then copies only descendants on the active branch, assigns fresh message and
attachment-part IDs, remaps each copied parent to the copied chain, and clears
edit/continuation provenance. The frontend sends the edited sibling and copied
descendants through one `SESSION_REPLACE` save; it does not re-run the language
model or copy sibling branches.

The save response must contain a unique canonical match for every requested
message, no unrequested message IDs, and parent links consistent with the
requested batch after canonical ID remapping. An invalid response rolls back
the optimistic batch and starts canonical history reconciliation. The backend
continues to own persistence and transaction boundaries.

## Revision Coordinator

Persisted existing-session mutations use a frontend revision coordinator. The
coordinator is the runtime gateway for persisted chat mutations and owns the
mutation-immediate expected revision, but it does not replace backend canonical
state. Revision commits are monotonic: an older allowed commit source that
resolves after a newer mutation must not move the coordinator's runtime revision
backward. The coordinator should expose source-specific commit APIs so
list/cache/event responses cannot accidentally become revision commit sources.

| value class | examples | revision rule |
| --- | --- | --- |
| Commit sources | Closed list owned by [Chat Revision Ownership](../../../cross-cutting/multi-tab/chat-revision.md) | May advance the coordinator revision through source-specific commit APIs. |
| Display and invalidation hints | React state, React Query cache rows, session-list responses, search results, operational workflow logs, portable export documents, dialog props, cross-tab event payloads, raw revision getters | Must not become mutation revision sources. |
| Monotonic guard | Older allowed commit source resolving after a newer mutation | Must not move the coordinator's runtime revision backward. |

Persisted stream start may recover session history inside the coordinator queue
before sending the stream request, because new-session autosave and title
generation can complete in adjacent async turns. While the stream is active,
same-session persisted mutations remain serialized behind the stream lifecycle.
The queue and revision-source contract is detailed in
[Chat Revision Ownership](../../../cross-cutting/multi-tab/chat-revision.md).

### Persisted mutation gate

The session-scoped gate is also the source of the current-chat mutation
availability projection. Cross-tab change hints and revision conflicts close
the gate and publish `canonical-update-required`; only an accepted settled
runtime-history apply publishes `available` again. React surfaces subscribe to
that projection instead of deriving availability from pending indicators,
query data, or revision values.

The Composer-adjacent pending-update notice explains this unavailable state
but does not own it. A contextual message-header hint may identify a strictly
proved sibling addition for presentation only; both apply surfaces still
delegate to the session lifecycle's complete identity and click-time safety
validation before the coordinator can reopen the gate.

The projection is early UI feedback, not mutation authority. While canonical
recovery is pending, current-chat controls that persist a send, message edit or
generation, message deletion, title update, or session deletion are disabled
with a recovery reason. Composer and inline-editor drafts, branch navigation,
scrolling, copy, and export remain available. The coordinator and service gate
checks remain responsible for render-to-click races and must reject a stale
action before it sends a persisted request. The visible-tab probe polls
independently of the tab's own stream, so an `unsettled` reading can be a
false positive from a local stream still writing that settlement; unlike a
cross-tab hint or 409, the probe defers such a reading until every
overlapping local stream episode ends, then closes once.

An app-global upgrade owner tracks whether the running runtime contract
version has been reported as mismatched by the reconciliation facade. The
first upgrade-required report for a given version closes a persisted
mutation gate that the coordinator checks before starting any queued
mutation or stream start; later reports for that same version dedupe against
the owner and do not reopen or re-close the gate. The gate stays closed for
the life of the tab, since only a runtime upgrade (a page reload onto a
compatible contract version) resolves the mismatch; the coordinator does not
attempt to re-open it from inside the same session.

## Recovery Failure Policy

Revision recovery failure uses a mutation-blocking policy, not an automatic
retry policy. The coordinator clears or withholds the unknown revision and keeps
the same-session gate from sending later persisted mutations until a later
canonical read succeeds. It must not start background retry loops, own toast
copy, navigate, or treat the failed recovery as a new backend revision source.
The originating chat surface keeps any already-owned local state, such as a
dirty save snapshot, composer draft, or finalized partial assistant text, and a
later explicit save, send, stream start, route entry, focus recovery, or history
refetch may attempt recovery again before another persisted mutation reaches the
backend.

Composer draft consumption follows authoritative send admission, not the
button's enabled appearance or the eventual stream result. A send rejected by
the session mutation gate before admission retains its text, attachment
previews, pending media ownership, and dirty marker, and its typed
`blocked-before-admission` result does not become failed persisted-action proof
or an unsaved retry. Once admitted, the composer consumes that draft exactly
once before asynchronous automation or streaming continues.

New-session auto-save uses the dirty-save job and may expose its existing manual
retry affordance because it owns a create-request snapshot. Existing session
save, edit, resend, regenerate, and continuation failures do not enter that
create-only job. When one of those persisted operations fails before its backend
mutation can safely complete, the chat page save-status surface may show that
changes are not saved, while the existing operation error still flows through
`NotificationProvider`. A later explicit user action or canonical history/focus
recovery must pass through the revision coordinator again before another
persisted mutation reaches the backend; no recovery-failure-specific retry
button is added for existing-session mutations.

### Non-effect vs notify-required rejection

A persisted action's `noop` result is a declared contract, not an
undifferentiated absence of effect: it distinguishes a rejection that occurred
in response to a user-initiated action from a non-effect that occurs as a
normal background result. Only the former requires the caller to surface
feedback through the existing operation-error notification path. The type that
owns this distinction (`PersistedMessageActionResult` in
`useChatPersistedActionOutcome.ts`) requires every user-response rejection to
carry a specific reason, so a caller cannot regain a silent, undifferentiated
noop by omitting one. Each action owner that generates a `noop` states which
side of that boundary it belongs to; the consuming save-status facade
(`persistedActionSaveStatus.ts`) owns routing a notify-required noop to the
notification path instead of the saved/unsaved projection.

## Provider Request Vs Persistence

Provider request payloads and persistence commands are separate contracts. A
workflow patch may add provider-only request messages, but those messages must
not become saved chat messages by accident. Persisted-session assistant
continuation uses the dedicated continuation API/use case so the source
assistant, generated continuation, optional source deletion, and final canonical
metadata have one owner. If a replay must reconcile a source that was already
deleted by a previous continuation attempt, the frontend trusts the backend's
persisted deleted-source proof in stream metadata; it does not infer deletion
authority from the request it sent.
