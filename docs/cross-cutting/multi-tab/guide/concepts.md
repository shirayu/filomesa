# Multi-Tab Concepts

Multi-tab behavior is hard because one backend account can have many browser
tabs, but each tab has its own React runtime, query cache, stream buffers,
mutation queues, focus state, and draft UI. Browser storage is shared by tabs,
but shared storage is not a safe source of truth for backend-owned data.

Without explicit contracts, a logout can stay invisible in another tab, two
tabs can race a refresh token rotation, an old chat save can silently overwrite
a newer one, and a streaming tab can lose generated content when another tab
marks the same session stale.

## Three Principles

1. The backend owns correctness.

   Auth sessions, persisted chat history, backend-backed settings, workflow
   records, media records, generation records, and durable settlement records
   are backend canonical state. A tab may cache or render them, but it must be
   able to recover by verifying with the backend.

2. Cross-tab events are lossy runtime hints.

   A hint may mark targeted queries stale, schedule a refetch, clean up scoped
   browser storage, reschedule auth timers, or move away from deleted state. It
   must not carry credentials, authorize a mutation, or become the value another
   tab treats as truth. If the hint is missed, route entry, focus, API
   responses, `/me`, and query refetch still converge through backend truth.

3. Persisted chat edits use backend revisions.

   Existing-session mutations send the revision the caller observed as
   `expected_revision`. The backend writes only when that revision is still
   current. A stale mutation fails with `SESSION_REVISION_CONFLICT` instead of
   overwriting another tab. Successful backend responses carry the next
   revision baton; frontend code does not predict revisions by adding offsets.

## Five State Classes

Every browser-held value belongs to exactly one class before a tab-sync rule is
chosen. The owner contract is [State Classes](../state-classes.md).

| Class | Beginner rule |
| --- | --- |
| Backend canonical state | The backend is authoritative across tabs, devices, and runtimes. Tabs refetch or reconcile it. |
| Browser persisted state | Public localStorage-backed UI continuity. Every key declares scope, logout behavior, and tab sync behavior. |
| Service-private browser state | Internal coordination keys such as event sentinels or refresh leases. Feature code does not touch them directly. |
| Tab-local state | Drafts, stream buffers, optimistic text, modal state, focus, scroll, and in-flight queues. Do not synchronize it directly. |
| Runtime hints | Cross-tab and native `storage` events. They accelerate convergence but never prove state. |

The common mistake is promoting tab-local state into shared browser storage
because it seems convenient. That usually breaks another tab's in-progress
work. Persist only a stable UI-continuity value, and use backend canonical
state for values whose correctness must survive tabs and devices.

## Runtime Hints And Recovery

A runtime hint answers "should this tab check something now?" It does not
answer "what is the new truth?" The subscriber effect should be targeted:
invalidate a session list, refetch one active session, clear user-scoped
storage after auth ownership has already cleaned up locally, or navigate away
from a deleted session.

Recovery is what makes hint loss acceptable. A tab that misses every event
still sees auth changes through `/me` or API responses, sees chat changes
through stale query refetch and runtime-history reconciliation, and prevents
unsafe writes through backend revision checks.

## Revision Baton

The revision coordinator is a mutation gateway, not a second source of truth.
It may commit a revision only from backend success responses, persisted stream
metadata, [settled runtime history responses](../chat-revision.md),
owner-scoped session metadata, terminal stop settlements, and create/import
success responses.

Display data is not a baton. React state, React Query cache rows, session-list
rows, dialog props, cross-tab event payloads, and raw getters may help render or
invalidate UI, but they do not authorize the next persisted mutation.

## Saved, Visible, Settled

These words deliberately describe different contracts:

| Word | Owner question |
| --- | --- |
| Saved | Did backend evidence prove every required persisted step for this UI action and target? |
| Visible | Does the originating tab keep the completed or recoverable result on screen without reload? |
| Settled | Did runtime history return a validated snapshot that can become canonical message-tree state? |

A stream can finish visibly before saved proof exists. A mutation can be saved
while the current tab still has to preserve branch selection, optimistic IDs,
scroll, and stream terminal state. A runtime hint can request reconciliation,
but only a settled runtime-history payload can grant canonical apply authority.

Durable settlement runtime details are owned by
[Durable Settlement Runtime](../../durable-settlement-runtime/README.md). This
guide only explains why the browser side waits for settled snapshots instead of
copying another tab's temporary state.
