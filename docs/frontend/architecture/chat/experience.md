# Experience

This document owns the cross-cutting chat continuity expectations that focused
contracts preserve.

## Experience Contract

A submitted user message, pending assistant message, stream chunks, and final
persisted message should feel like one continuous turn. Editing or continuing a
message must preserve branch intent and media references. Attachment drafts
belong to the composer/editing surface until saved. Modal dialogs, file
drag/drop, and focus management must not accidentally submit, overwrite, or lose
drafts. Stream controls should reflect actual runtime state, including
cancellation and terminal errors.

Persistence success and visible success are related but separate chat
experience contracts. When a chat action changes the message tree, backend
evidence may prove the action was saved, but the current tab must also continue
to show the completed user-visible result without requiring reload. A stream
finish, Promise resolution, notification, or saved status projection cannot
stand in for the visible tree, active branch, and non-streaming terminal state.
Likewise, a locally visible result without backend evidence must remain unsaved
or dirty instead of being presented as persisted.

Canonical convergence must preserve user intent that is still owned by the
current tab. Refetch and cross-tab recovery may update matching backend records,
IDs, revisions, and metadata, but they must not move an active branch back to an
older sibling, remove recoverable generated content, or hide a just-finished
assistant response that the backend has already accepted. If the backend rejects
or conflicts with the action, the owning chat surface keeps any local partial or
dirty state it is responsible for and reports the save or stream outcome through
the proper owner.
When a same-tab stream-backed action settles successfully, the backend settled
selection represents the accepted branch for that turn. The current tab should
therefore converge to the selected completed leaf instead of preserving the
pre-send, pre-continue, or pre-edit active leaf merely because that old leaf
still exists in the graph.

## History Exploration Ownership

History list filters, sort order, pagination totals, and bounded row previews
are backend-owned contracts. The frontend consumes the generated API contract
and must not infer totals or search results from its currently loaded session
page. Session-list title filtering stays a history-page contract on the
session-list endpoint; it is separate from message search. Message search has
two deliberately separate entry points. The global search modal
(`features/global-search`, see [UI Architecture](../ui.md#global-search))
searches across all sessions via the user-scoped content-search contract. While
a chat session is open, Ctrl/Cmd+F opens the message-list-owned session search
surface, which searches the active branch already loaded in the client and can
navigate the virtualized message list. Session search is not a replacement for
global search: it has no backend query, does not include inactive branches, and
does not create a dedicated search page. Opening session search closes the
global search modal so the two surfaces are never shown together.

History desktop and compact layouts are projections of the same session rows and
navigation/action owners. Width changes may stack or align the fields, but must
not change query state, pagination units, modifier-click link behavior, or the
keyboard/touch path to session actions. Opening the global search modal remains
a separate action from title filtering, and its displayed count comes from the
backend response rather than local snippet matching.

## Temporary Chat Leave Decisions

Temporary chat leave decisions are chat-owned state transitions, not generic
settings dirty state. The shared navigation leave guard may capture links,
browser history POP, and unload attempts, but the chat feature decides whether a
pending leave should save the temporary chat, reset it, or discard composer
drafts and attachments. Other features must not inspect or reinterpret the
TempChat save action as their own dirty contract.

The chat page owner also owns the temporary reset command: it clears temporary
messages and the temporary title as one transition and registers that command
with the existing reset transport. Navigation and layout code only confirm or
perform the route transition; they must not wire per-callsite temporary-title
clearing, because that contract is enforced structurally instead: the temporary
title is cleared unconditionally the moment the chat page owner's session
transition detection observes the session identity change, regardless of
whether the transition went through the reset command. This makes the
temporary-title clear a property of any session transition rather than a
manually-wired side effect that individual navigation call sites (sidebar
history clicks, browser back/forward, direct URL navigation) could omit.
Session history synchronization hydrates persisted sessions and does not infer
temporary-title resets. Page-title projection selects a persisted title only
for a persisted session and a temporary title only in temporary mode; the
generic page-title hook only applies the selected value to the document.
