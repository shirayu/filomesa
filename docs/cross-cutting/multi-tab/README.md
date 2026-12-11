<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/features/chat/components/layout/ChatHeaderModelSelector.tsx:
  - ChatHeaderModelSelector
frontend/src/hooks/resources/ModelRuntimeProvider.ts:
  - ModelRuntimeProvider
frontend/src/hooks/resources/useModelControl.ts:
  - ModelControlProvider
frontend/src/hooks/resources/useModelLeaseLifecycle.ts:
  - useModelLeaseLifecycle
-->

# Cross-Cutting / Multi-Tab Runtime

Multiple browser tabs share backend state and browser storage, but each tab has
its own React runtime, query cache, stream buffers, and UI draft state. This
directory is the map for those boundaries. Detailed contracts stay in the owner
documents linked below.

## How To Read This Directory

Start with [State Classes](state-classes.md): it defines the five state
classes referenced throughout this directory (backend canonical state,
browser persisted state, service-private browser state, tab-local state, and
runtime hints), and the remaining pages assume that vocabulary.

Use [Multi-Tab Guide](guide/README.md) when learning the area for the first
time. The guide explains the same contracts in reading order, while this
directory remains the owner map for stable boundaries.

| Page | Answers |
| --- | --- |
| [Multi-Tab Guide](guide/README.md) | What should a new maintainer read first before changing multi-tab behavior? |
| [Guide Concepts](guide/concepts.md) | What are backend truth, runtime hints, tab-local state, revisions, settled runtime history, and saved/visible/settled differences? |
| [Guide Scenarios](guide/scenarios.md) | How do logout, refresh, save, conflict, stream/Stop, and missed-event recovery behave across tabs? |
| [Guide Visual Reference](guide/visual-reference.md) | Which quick diagrams help classify state, runtime hints, revision batons, saved proof, and stream-safe apply? |
| [State Classes](state-classes.md) | What are the five state classes every tab's values fall into, and what cross-tab rule does each one follow? |
| [Event And Recovery Contract](events.md) | What may a cross-tab event or `storage` event do, who may a subscriber target, and how does a missed event still converge? |
| [Generation Hint Contract](generation-hint.md) | How does the lossy cross-tab generating hint broadcast, track, and self-clear episodes without becoming canonical state? |
| [Auth And Refresh Ownership](auth-refresh.md) | Who owns refresh coordination and the auth-required marker, and how do other tabs converge on backend auth state? |
| [Chat Revision Ownership](chat-revision.md) | Where do persisted mutation revisions come from, and why can't React state or cross-tab payloads become a revision source? |
| [Streaming And Abort Recovery](streaming-recovery.md) | How does a stream's terminal outcome decide revision recovery, saved status, and cross-tab visibility without losing generated content? |

Durable settlement details live under
[Durable Settlement Runtime](../durable-settlement-runtime/README.md). Link
there for durable action, settlement projection, runtime history, recovery,
version, epoch, and cutover ownership instead of duplicating those contracts in
the multi-tab pages.

## Reading Order

Start here when a change can be observed from another tab, can miss a cross-tab
event, or mutates persisted chat state from stale UI.

1. [Local Storage](../../frontend/architecture/localstorage.md) for persisted
   browser key scope, logout behavior, tab sync behavior, and service-private
   keys.
2. [Auth](../auth.md) for browser-session source of truth, login/logout/refresh
   cross-tab hints, refresh locking, and missed-event recovery.
3. [Chat Persistence](../../frontend/architecture/chat/persistence.md) for chat
   invalidation, revision coordination, and mutation recovery gates.
4. [Chat Streaming](../../frontend/architecture/chat/streaming.md) for streaming
   gates, deferred invalidation, and stream terminal action handling.
5. [Repository And Unit Of Work](../../backend/architecture/repository_persistence.md)
   for owner-scoped conditional mutation, revision baton ownership, and
   persisted retry/no-op classification.
6. [Error Handling](../../backend/architecture/error_handling.md) for stable
   conflict errors such as `SESSION_REVISION_CONFLICT`.

## Model Lease Ownership

Model availability across tabs is represented by backend-owned, owner-scoped
leases. The frontend reads the generated lease projection and sends generated
acquire/release commands with a memory-only runtime owner identity; it does not
maintain a parallel lock source of truth or a feature-owned keep-alive timer.
Provider renewal, unload coordination, and expiry recovery remain lifecycle
responsibilities outside feature hooks. A lease from another owner is not
released by a local owner command, and backend expiry remains authoritative
when a tab disappears.

The lease control revision is the backend fence between TTL recovery and an
explicit all-tab release. The current tab keeps the revision of its explicit
acquire only in memory; recovery includes that revision and discards the intent
when the backend projection is newer. Ownership presentation distinguishes an
unlocked model, a current-tab lease, an other-tab lease, and a mixed projection.
Only the current-tab lease may use the owner-scoped release; an other or mixed
projection opens the confirmed user/model-scoped release-all command.

A single app-global model-runtime composition (`ModelRuntimeProvider`, mounted
once in `frontend/src/App.tsx` inside the router and above the routes, never
per-route) gates the lifecycle on authentication and nests the
`ModelControlProvider` lease composition. `ModelControlProvider` mounts
`useModelLeaseLifecycle`, which owns the frontend half of the lifecycle: it
renews every lease this runtime owner holds on an interval well inside the
backend TTL, reconciles the projection from the backend on focus/visibility
return, and releases owned leases on a best-effort basis on cross-tab logout
and tab teardown. An unauthenticated tab starts no lease lifecycle. Route
changes and feature-hook unmount/remount do not start, stop, or reset this
lifecycle.

## Verifying Contracts

The multi-tab contracts are protected by the following named entry points:

- Runtime ownership: [cross-tab singleton export check](../../../scripts/lint/ts/architecture/check-cross-tab-singleton-export.ts)
  and its [checker test](../../../scripts/lint/ts/architecture/check-cross-tab-singleton-export.test.ts).
- Browser storage scope and tab-sync registration: [storage registry test](../../../frontend/src/constants/storage-registry.node.test.ts).
- Model lease app-global placement and lifecycle: [App composition test](../../../frontend/src/App.test.tsx),
  [ModelRuntimeProvider placement test](../../../frontend/src/hooks/resources/ModelRuntimeProvider.test.tsx),
  and [lease projection/renewal/release test](../../../frontend/src/hooks/resources/useModelControl.lease.test.ts).
- Stable application error vocabulary used by recovery paths: [error-code contract check](../../../scripts/lint/py/contracts/check_error_codes.py)
  and its [entrypoint test](../../../tests/unit/scripts/test_check_error_codes_entrypoint.py).
- Production browser convergence: the multi-tab suites under
  `tests/e2e/multi_tab/` and the continuation convergence suite follow the
  [E2E policy](../test.e2e.md); revision convergence is additionally pinned by
  its checked scenario manifest
  `tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json`.
- Owner contracts: [event and recovery](events.md), [state classes](state-classes.md),
  and [chat revision ownership](chat-revision.md).

These checks validate the boundaries; the owner pages explain the intended
behavior and responsibility split.

## Compatibility Boundary

Cross-tab hints may be added or ignored without changing persisted meaning.
Changing backend canonical state, request shapes, revision requirements, error
codes, storage key scope, logout behavior, or tab sync behavior is a contract
change. Update the owner source of truth, generated artifacts, tests, and this
map when those boundaries move.

Planning notes, retired implementation task identifiers, endpoint inventories,
and historical unresolved items do not belong in permanent multi-tab docs. Keep
those records in task planning artifacts or checked fixtures, and describe only
the stable owner boundary and the check that protects it here.
