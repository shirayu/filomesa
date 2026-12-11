<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/hooks/useLocalStorage.ts:
  - useLocalStorage
frontend/src/services/crossTabEventBus.ts:
  - crossTabEventService
-->

# Multi-Tab / State Classes

Every value a browser tab holds falls into one of five classes. The rest of
this directory's pages assume this vocabulary: they say "tab-local state" or
"runtime hint" without redefining what those terms cover.

| class | owner | examples | cross-tab rule |
| --- | --- | --- | --- |
| Backend canonical state | backend | browser auth sessions, persisted chat sessions and messages, media records, workflow definitions and execution history, generation records, backend-backed settings | Authoritative across tabs, devices, and runtimes. Browser tabs may cache or render it, but they do not own the persisted truth. |
| Browser persisted state | registered storage contract | public localStorage keys for UI continuity | Survives refresh or browser restart. Every public key must register scope, logout behavior, and tab sync behavior. Public keys describe UI continuity only. |
| Service-private browser state | owning service allowlist | cross-tab transport sentinels, refresh leases | Supports runtime coordination. These keys are allowlisted separately and are not user-facing state. |
| Tab-local state | one React runtime | composer drafts, stream buffers, optimistic assistant text, drag/drop state, modal state, focus, scroll intent, temporary leave decisions, in-flight mutation queues | Not synchronized directly across tabs. It may be reconciled from backend canonical state after the owning feature reaches a safe transition point. |
| Runtime hints | event publisher and subscriber | cross-tab events, native `storage` events | Lossy acceleration only. Hints may wake another tab, mark targeted queries stale, schedule a refetch, clean up scoped storage, reschedule auth timers, or navigate away from deleted state. They never write source-of-truth state, carry credentials, or authorize a mutation. |

The [storage registry test](../../../frontend/src/constants/storage-registry.node.test.ts)
owns the machine-checked registration boundary for browser-persisted and
service-private storage keys.

## Native Storage Synchronization Is a Separate Path

The cross-tab event transport and the public `storage` listener used by
`useLocalStorage` are separate synchronization paths. Their stable boundary is:

| path | producer and payload | gate | consumer and effect |
| --- | --- | --- | --- |
| Public browser-storage synchronization | Another tab's registered storage write; the native event carries the changed key and serialized value. | The registered key's `tabSyncBehavior` must be `"notify"`. | `useLocalStorage` updates that key's local hook state directly; it does not enter the cross-tab event bus or Provider. |
| Private storage-sentinel transport fallback | `crossTabEventService.publish` serializes a cross-tab event envelope into the private sentinel key. | Used only when `BroadcastChannel` is unavailable. | `frontend/src/services/crossTabEvents.ts` parses the sentinel's native `StorageEvent`, applies transport validation, and dispatches through the Provider-registered service to feature subscribers. |
| BroadcastChannel transport | `crossTabEventService.publish` sends a cross-tab event envelope. | Used when `BroadcastChannel` is available. | The Provider-owned transport service validates and dispatches through the event bus to feature subscribers. |

The public native listener updates a registered browser-persisted key only
when that key's `tabSyncBehavior` is `"notify"`; a `"silent"` key does not
become a cross-tab notification through that path. The private sentinel
fallback is the exception to the shorter phrase "native storage events are not
cross-tab event envelopes": its native event is the transport carrier for an
envelope, while the public listener's event carries only a registered storage
value. Neither path carries backend canonical state. The key scope, logout
behavior, and public tab-sync gate are owned by [Local
Storage](../../frontend/architecture/localstorage.md).
