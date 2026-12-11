# Runtime UI

This document owns chat runtime interaction boundaries that are not persistence contracts.

## Scrolling And Rendering

Scrolling behavior is part of the chat experience contract. New message content
may auto-follow only while the user remains at the bottom; manual scroll intent
should be respected. This follow/pause decision is owned by the message list's
scroll hook and applies uniformly to every message update source (streaming
chunks, session switches, and non-stream updates such as remote or cross-tab
recovery) rather than being special-cased to the streaming path. Rendering
should avoid unnecessary reflow during streaming and attachment updates.

The chat facade releases React development User Timing measures after each chat
commit and when the chat page leaves the tree. These measures are diagnostic
render metadata, not application state; application-owned measures remain
available. This keeps repeated streamed renders from accumulating diagnostic
entries without changing visible messages, branch selection, or stream state.

The Virtua `VList` is the sole message-list scroll owner for both following and
paused states. Pause changes only the follow policy and its control UI; stream
state, timers, and input-intent callbacks never replace the owner. Wheel and
touch input provide intent evidence, while the VList offset notification is the
only source that may pause follow after a measured upward movement away from
the bottom. Programmatic and resize-driven notifications without that evidence
must not pause follow, and ordinary message or remote updates preserve a
paused reading position on the same session. See
[Message Navigation Minimap](./message-navigation-minimap.md) for the
scrollbar-gutter minimap's snapshot and scroll-ownership contract.

## Inline Editor Offscreen Indicator

When the inline message editor is active and its real DOM target no longer
intersects the message list viewport with positive area, an offscreen
indicator appears so the user does not lose track of an in-progress edit.
Visibility is decided by `IntersectionObserver` against the editor's actual
DOM root, not by message index: a message item can be partially visible while
its editor target is fully offscreen, and a zero-area boundary touch does not
count as visible. This owner (`useMessageScroll`'s editing-visibility
sub-hook) is scoped to the single active editor and shares no state with
`shouldFollowRef`, `isAutoScrollPaused`, or paused-offset memory.

Activating the indicator's jump action returns the editor to view without
changing the URL, browser history, or auto-follow state. If the editor's DOM
is virtualized away, the jump is two-stage: it first scrolls the owning VList
to the editor's message index, then performs an exact alignment once the
target DOM mounts. The indicator and the generation-progress overlay share a
single overlay owner in `MessageListViewport` so both remain independently
operable when they co-occur, wrapping instead of overlapping at narrow
widths.

Session-opening position is a separate contract from streaming auto-follow. The
setting controls only the first persisted-history hydration for a session:
`top` leaves the list at its initial position, while `bottom` schedules one
bottom scroll even when auto-follow is disabled. The boundary owner waits
through intermediate old-message and empty renders before classifying the new
session history. Temporary-to-saved identity promotion, ordinary appends, and
history refetches preserve the current position or use the existing follow
decision rather than reapplying the opening setting. A deep-link jump is
scheduled after the initial position and therefore remains the final user
intent.
Streaming completion may retry bottom-follow for a few animation frames while
auto-follow is active, because final Markdown rendering can change message
height after the stream state flips. When the user has paused auto-follow to
read earlier content, completion and subsequent message updates — regardless of
whether they originate from a stream, a same-tab mutation, or a remote/cross-tab
update — must preserve that reading position instead of forcing a bottom
scroll.

## Visible Message Continuity

The UI message tree, active branch, and operation state are runtime UI
contracts, not byproducts of persistence proof. For send, edit, edit-and-submit,
resend, regenerate, continuation, stop/abort partial, delete, and history
refetch flows, the owning chat state or facade must make the post-action visible
state explicit. Tests for message-changing actions should assert the visible
message tree and active-branch outcome in addition to save status when the
operation claims user-visible completion.

Completed or recoverable content must not disappear from the current tab merely
because canonical reconciliation is still pending. A persisted assistant
response that appears after reload but disappears before reload is a runtime UI
contract violation even if save status was calculated correctly. Canonical ID
replacement must keep message storage, tree links, active IDs, and visible
branch projection aligned.

Branch navigation and visible branch selectors are projections of the applied
chat tree. They may derive branch controls, sibling counts, and the selected
path from the current validated tree, but they must not repair missing parents,
invent siblings, or infer the final selected branch from stream terminal hints.
Message header sibling position indicators follow the same projection-only
boundary: they may display the current branch's sorted sibling position, but
they must not become a selection or graph repair owner.
Runtime-history settled apply commits the graph and active leaf together, so
parent changes, deleted-source continuations, and canonical replacement of
optimistic IDs share the same visible-tree owner instead of action-specific UI
patches.
Same-tab stream completion keeps the local finished assistant visible while it
requests runtime-history reconciliation; the terminal frame itself must not
replace the tree with persisted IDs, parents, or deleted-source hints. When a
backend runtime-history settled payload is applied, the resulting active branch
and sibling counts should match the same session after reload.

Remote presentation acceptance uses one complete identity: session, revision,
settlement generation, and the generated runtime `selection`. Latest leaf is a
display hint only and never selects the applied branch. Settlement generation
is required proof, not an optional comparison value; a missing generation is a
non-effect recovery outcome even when both sides are missing it. Strict
identity equality is separate from older/newer ordering, and a same-clock
selection mismatch is a contract conflict rather than a newer snapshot. Only
an exactly matching generation and selection may support a title-only
equivalence shortcut. Pending or rejected snapshots must not alter the visible
tree, selection, revision baton, generation, mutation gate, or pending-clear
state; the explicit apply owner consumes this contract.
For same-tab successful persisted terminals, the settled `selected-leaf`
selection owns the terminal active branch. This bypass is gated by the origin
classifier proving `local-proven` (matching backend action cause and tab-local
ledger entry), not by which trigger requested the refetch: an unrelated
visibility, focus, or cross-tab event racing the same completion must not
defeat it, and a `local-proven` settlement must not be able to leak into
another session's or another tab's terminal-selection bypass. Page history
apply must not replay a pre-terminal preserved active leaf when the backend
settled payload selects the completed branch. Pending delete fallbacks remain
explicit deletion intent, and cross-tab latest-leaf convergence remains a
separate hint path rather than a replacement for same-tab terminal selection.

History refetch may replace runtime UI state only when the owning effect can
preserve current-tab continuity. Matching canonical records can update IDs,
metadata, revision, generation information, and saved proof. Stale refetch data
must not remove in-flight stream content, a just-finished assistant result,
edited sibling intent, or an active branch that was established by a newer local
action. When backend state proves deletion or conflict, route, stream,
persistence, and save-status owners decide the visible fallback rather than a
generic query row overwriting the tree.

Message operation state such as editing, resending, regenerating, loading, or
saving controls indicators and disabled controls only. It is not persistence
evidence and must not override the message tree, active branch, or stream
terminal decision.

The known edit-and-submit regression class belongs to this contract: after an
edited user message is submitted and an assistant response finishes, the edited
user sibling and generated assistant must remain visible in the active branch
without reload. Frontend history-effects tests and the stream-convergence E2E
scenario cover this behavior.

## Pending Remote Presentation State

When the visible-apply safety gate (defined by the fixture in
`remotePresentationContract.ts` and evaluated in production by
`evaluateHistoryForPresentation`) does not resolve to an immediate apply, the
settled snapshot is held as a tab-local, non-persistent, non-event-sourced
pending snapshot (`useChatPendingRemotePresentation`) instead of being applied
to the visible tree. Its session-wide notice renders immediately above the
Composer from that pending snapshot's presence and explains that persisted
changes are paused while the tab-local draft is retained; it never derives its
own visibility from a cross-tab event.

The pending snapshot may also carry a display-only `sibling-added` hint and
target message ID. That hint is derived from the pre-apply visible graph and
the settled canonical graph only when existing payloads and edges are
unchanged, all additions form one path, and its root is a sibling of a message
on the displayed branch. The matching message header may then render a second
apply affordance beside its applied-tree branch controls. Unproved,
replacement, deletion, descendant-append, or multi-branch shapes use the
generic hint and have no contextual target. Neither hint changes sibling
counts, inserts a pending node, or substitutes for the pending apply identity.

Presentation provenance is a closed, branded contract owned by
`remotePresentationProvenanceContract.ts`. `initial` and `local-proven` are the
settled-data origin classifier's output; `unknown` is that same classifier's
output for a settlement this tab cannot prove it caused, and never means
"confirmed remote"; `accepted-apply` is write-authority provenance recorded
only when the explicit pending-update apply commits, never produced by the
classifier. Origin is a different question from the fetch trigger that caused
a refetch, is presentation-only, and is never wired into canonical identity
equality, clock ordering, or the mutation gate; see
[Multi-Tab / Event And Recovery Contract](../../../cross-cutting/multi-tab/events.md)
for the full origin vocabulary, trigger/origin separation, and ledger/cause
evidence. The transition table in that provenance contract file is the
independent source for provenance handoffs. Pending snapshots may carry
`unknown`, `initial`, or `local-proven` for a retained partial. Provenance does
not replace the safe/unsafe presentation matrix: stream, mutation, dirty-state,
and reconciliation gates remain orthogonal.

The pending snapshot's owner clears it on:

- session switch, to another session or to no session (a new session has no
  relationship to another session's pending update);
- convergence to the same settled identity (the full typed identity), whether that
  convergence is driven by a later remote settle or by this tab's own action
  reaching the same state.

A validated title-only hint whose graph, selection, and settlement-generation
identity matches the visible state may bypass the position gate because it does
not change branch, scroll, or indicator state. It must still pass the unsafe
presentation checks first; unsafe stream, mutation, dirty-state, or
reconciliation windows remain pending and cannot reopen the revision or
mutation gate.

Explicit apply is owned by the chat session lifecycle facade. It revalidates
the complete pending identity and local safety at click time before loading a
graph or taking the title-only shortcut. On success it commits the visible
tree or title-only result, revision, settlement generation, mutation gate,
pending clear, and the caller-owned cross-tab hint consumption as one accepted
outcome. Stale, incomplete, unsafe, or failed applies leave every owned
surface unchanged. The Composer-adjacent notice and any proven sibling
affordance call this same owner and remain available while a valid pending
snapshot exists.

An open inline message editor is tab-local authoring state and makes remote
presentation apply unsafe. The editor reports only whether it owns a draft;
the presentation owner does not copy or inspect draft content. While that
evidence is true, automatic and explicit apply leave the editor, visible tree,
revision, mutation gate, and pending snapshot unchanged. The existing cancel
or discard action releases the evidence so the same pending update can be
applied afterward. Composer state is outside the canonical message tree, so an
otherwise accepted apply preserves its text and attachments without blocking
the apply. This boundary is intentionally limited to Composer and inline
message editing rather than a general dirty-state registry.

### Graph-Shape Auto-Apply Ownership

The cross-tab event is only a refetch hint. Auto-apply authority comes from the
relationship between the pre-apply visible graph and the canonical settled
graph, together with the tab-local safety and scroll-following gates.

A tab with no visible messages may apply its first settled graph while it is
following. For an established visible graph, automatic application is limited
to an identity-preserving descendant append: every visible message, parent
edge, and presentation payload remains unchanged, the active message is the
visible latest leaf, and every added message forms one path from that leaf to
the incoming latest leaf. The same rule is used whether a cross-tab event
triggered the refetch or visibility/focus recovery discovered the change.

Sibling branches, deletion, replacement of an existing message or parent edge,
extra branches, and any graph whose relationship cannot be proved remain in
the tab-local pending snapshot even while the tab is following the bottom.
They do not change the visible tree, active branch, revision gate, or stream
state before explicit apply. Initial hydration and descendant append remain
subject to the independent scroll-following and unsafe preconditions (stream,
persisted mutation, dirty optimistic state, and just-finished reconciliation).

## Drop And Modal Coordination

Global drag/drop affordances route to the active chat surface only when no modal
or focused control should receive the interaction. Hidden modal contents must
not run active data queries unless gated by open state.

`useMessageEditingLifecycle` owns the message edit transaction's external
interaction boundary independent of the editor DOM's mount state, since
`InlineMessageEditor` renders inside a virtualized list item and can unmount
while editing state is still live. It registers a document-level capture-phase
`pointerdown` listener only while an edit is active, so it observes external
pointer activity even over nonfocusable targets or after the editor node is
gone; the current fieldset node, attach-menu Portal open state, and inline text
attachment editor dirty state are evidence supplied synchronously by callback
refs, not inferred from timers. Keyboard focus leaving the fieldset remains the
`blur` handler's own concern and is evaluated independently of pointer
activity. Neither path suppresses or replays the external element's own
handling of the interaction.

## Workspace Inspector And Composer

The chat workspace keeps the message column, header, title/model controls, and
Composer as the primary composition. The application viewport owns the bottom
safe-area inset; the Composer owns only its local surface spacing, keeping
Send/Stop and Attach directly reachable. It uses the shared `md` breakpoint for
authoring behavior. Compact input treats
Enter as a newline and Ctrl/Cmd+Enter or the send button as submit; wide input
uses Enter to submit and Shift+Enter for a newline. Enter during IME composition
never submits.

The chat page owns the persisted `isPinned` setting, while ParametersPanel
owns only the transient `isPeekOpen` interaction state. A pinned desktop
inspector occupies its inline rail; an unpinned rail can reveal the same panel
content as a pointer-hover or keyboard-focus overlay without changing the
message column geometry. The header receives explicit pin-change and collapse
callbacks; those actions must not share a generic toggle contract. Pinning the
overlay returns it to the inline rail.
Compact view opens that shared content through the explicit Parameters Sheet,
which owns the modal viewport and safe-area mechanics. Workflow, execution, and
debug-log tabs remain feature content owned by the shared panel rather than
being duplicated for the overlay or Sheet.

Message and session contextual actions follow the same input-equivalence rule.
Fine-pointer layouts may reveal frequent reversible message actions and session
quick actions on hover, but the surrounding action region reserves its space and
reveals those controls on focus-within as well. Coarse-pointer layouts use an
always-reachable overflow trigger with the same command callbacks. Message body
and session title inline editing remain direct activation paths; the overflow
surface is an additional route, not a replacement. Destructive commands retain
their existing IntentAlertDialog confirmation and disabled-reason behavior.

Branch navigation renders sibling position and edge-disabled controls only when
the message has siblings. Diagnostic metadata is opened by an explicit
keyboard/touch-capable Popover trigger; a browser Tooltip or `title` attribute is
not the only access path.
