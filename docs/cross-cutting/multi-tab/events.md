<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

filomesa/domain/value_objects/auth_status.py:
  - AuthStatus
filomesa/domain/value_objects/cross_tab_event.py:
  - ChatSessionChangedMutation
  - ChatSessionGenerationPhase
  - CrossTabEventType
filomesa/domain/value_objects/durable_runtime_contract.py:
  - PresentationOriginKind
frontend/src/constants/cache.ts:
  - SERVICE_STORAGE_KEYS
frontend/src/features/chat/facade/presentationOriginContract.ts:
  - classifyPresentationOrigin
frontend/src/features/chat/sessions/chatLocalActionLedger.ts:
  - registerLocalAction
frontend/src/features/chat/sessions/sessionDepartureManager.tsx:
  - SessionDepartureProvider
frontend/src/hooks/resources/useModelLeaseLifecycle.ts:
  - useModelLeaseLifecycle
frontend/src/hooks/useUserSetting.tsx:
  - UserSettingProvider
frontend/src/services/CrossTabEventProvider.tsx:
  - CrossTabEventProvider
frontend/src/services/crossTabEventBus.ts:
  - crossTabEventService
frontend/src/types/api/contracts.gen.ts:
  - CHAT_SESSION_CHANGED_MUTATION
  - CROSS_TAB_EVENT_TYPE
  - PRESENTATION_ORIGIN_KIND
-->

# Multi-Tab / Event And Recovery Contract

Cross-tab events are loss-tolerant. The transport service ignores unknown,
invalid, stale, far-future, duplicate, and same-tab echo events before feature
subscribers run. Duplicate suppression is bounded by the service's recent event
ID cache, not an unbounded ledger. Event freshness prevents an evicted old hint
from becoming actionable again after cache rollover. A missing event must not
leave backend-backed state permanently stale. Event-missed recovery is owned by
the explicit auth, chat, settings, and refresh-retry hooks described below;
it does not depend on React Query's built-in window-focus refetch, which is
disabled by `refetchOnWindowFocus: false`. This recovery does not replay an
unreceived local logout intent if backend invalidation also failed; the event
contract is loss-tolerant, not a durable profile-wide intent log.

| recovery area | owning hook | recovery boundary |
| --- | --- | --- |
| Auth | `frontend/src/hooks/auth/useAuth.tsx` | Verifies backend auth state when visibility recovery detects a potentially missed auth event. |
| Chat | `frontend/src/features/chat/facade/useChatPageEffects.visibleRecovery.ts` | Recovers the active persisted session on visibility/focus and periodically compares its accepted revision and settlement generation with the lightweight backend probe. |
| Settings | `frontend/src/hooks/useUserSetting.tsx` | Reloads the provider-owned setting snapshot after a hint or visibility/focus recovery. |
| Refresh retry | `frontend/src/hooks/auth/useTokenRefreshRetryEvents.ts` | Retries the pending refresh path when visibility returns or the network reconnects, within the refresh lifecycle owner. |

The feature owners above are the recovery path; the query client's built-in focus behavior is not an additional recovery owner.

## Focus And Visibility Recovery Ownership

Focus and visibility recovery is owned by the feature hooks in the table above.
The transport does not turn a focus signal into a global refetch, and React
Query's disabled built-in focus behavior is not a second owner. Each hook
decides which backend-backed snapshot or lifecycle it must verify and how to
preserve tab-local visible state while doing so.

While an active persisted chat remains visible, the same page owner schedules bounded
lightweight probes so a missed event converges without a visibility transition. Matching
accepted revision and settlement generation are a non-effect; mismatch, unsettled state,
or unknown local identity closes the existing session mutation gate, whose listener
starts canonical full reconciliation. A later mismatch restarts that reconciliation even
when an earlier failed attempt left the gate closed, so the blocked session does not
depend on another event to recover. While closed, a persisted mutation or stream start
attempted against that session is rejected rather than reaching the backend; only an
explicit or immediate settled apply that is accepted (never a plain response commit)
reopens the gate. The scheduler never applies probe payloads, and hidden state,
auth/session changes, and unmount cancel it.

Overlapping event and gate notifications are coalesced by the session-scoped
reconciliation episode rather than starting parallel reads. An active recovery
read remains eligible to deliver its settled result, and a notification that
arrives while an unsettled attempt is in flight can wake the next attempt
immediately. A query caller's abort releases only that caller's participation;
the shared episode stops only when no caller remains, while lifecycle cancellation
such as departure, unmount, hidden state, new-stream, or Stop still cancels the
episode for the owner.

## Transport And Payload Boundaries

### Bus proxy absence is a no-op

The `crossTabEventService` bus proxy is safe during the interval before a
`CrossTabEventProvider` registers its transport. A publish in that interval
does not throw or dispatch; a subscribe registers no handler and returns a
no-op unsubscribe function. This is a lifecycle-gap behavior, not a delivery
guarantee; feature code must remain correct when a hint is lost.

### Event payloads carry hints, not canonical state

An event envelope carries transport identity and a payload limited to the
routing identity and change kind required by its subscriber. A chat session
change payload is the session ID plus the closed mutation kind; it does not
carry a title, message tree, revision, saved value, or other canonical state.
The receiving owner refetches or reconciles from its authoritative source.
Stream-backed `send`, `edit`, `resend`, `regenerate`, and `continuation` actions
all map to the `saved` chat mutation hint after their persisted outcome; the hint
identifies work to recover and is not proof that the payload itself is current.

### `sourceTabId` identity lifecycle

`sourceTabId` is generated for a tab and stored in `sessionStorage` when that
storage is available. When navigation timing reports `"reload"`, a valid stored
identity is retained. For `"navigate"` or unavailable navigation timing, the
service rotates the stored identity, including an identity copied into a newly
opened or duplicated tab, so same-tab echo filtering does not confuse the two
tabs. Invalid stored values are replaced. If session storage access fails, the
service returns a newly generated volatile identity for that service instance;
the ID is an event-routing identity, not a user or session identity.

### Transport capability and private storage sentinel

`BroadcastChannel` is an optional transport capability. When it is unavailable
or cannot be constructed, the service listens for native `storage` events and
publishes the serialized envelope through the service-private
`SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL` key. The write is immediately
followed by sentinel removal so the key is a notification carrier, not a
persistent event log. Native storage delivery is cross-tab by browser
contract, and the service still rejects same-tab echoes, stale envelopes, and
duplicates before subscriber dispatch.

Access to browser storage can itself be unavailable or throw (for example in a
restricted browser context). The service treats a failed capability probe or a
failed sentinel write as a transport miss and keeps publishing non-throwing;
auth, settings, chat, and refresh owners retain their explicit visibility,
focus, and backend recovery paths. The sentinel's localStorage lifecycle is
separate from the sessionStorage tab identity: closing the transport removes
the native listener or closes the channel, but does not delete the tab
identity.

The cross-tab service contract owns event-payload shape and parsing. The closed
event-type, chat-mutation, and generation-phase vocabularies (`CrossTabEventType`,
`ChatSessionChangedMutation`, `ChatSessionGenerationPhase`) are Python `StrEnum` (`filomesa/domain/value_objects/cross_tab_event.py`),
generated into `frontend/src/types/api/contracts.gen.ts` like the other closed
StrEnum-sourced contracts there (for example `AuthStatus`). Publishers,
subscribers, and parsers import the generated `CROSS_TAB_EVENT_TYPE`/`CHAT_SESSION_CHANGED_MUTATION`
runtime objects and derived types through the service contract module rather
than duplicating browser event strings. These values are runtime hints, not
backend API enums; no OpenAPI schema exposes them.

The closed event vocabulary and its mutation mapping are a cross-tab compatibility boundary; renaming, removing, or adding a value must update the Python source of truth, generated consumers, and independent checks. See the [multi-tab compatibility boundary](README.md#compatibility-boundary).

The transport service owns temporal acceptance separately from envelope shape
parsing. Freshness and deduplication protect subscriber dispatch only; they do
not prove backend state, authorize persisted mutation, or replace feature-owned
missed-event recovery. Ignored stale or far-future hints do not trigger broad recovery by themselves.

Feature code (hooks, providers, components) consumes the cross-tab event
service through the bus proxy, never by importing the transport module's
service instance directly. The transport module's instance opens a
fixed-name browser channel; a Provider owns the instance's lifecycle and
registers it with the bus so subscribers reach exactly the instance that
Provider scopes, instead of a module-level singleton that any concurrently
running runtime (including concurrently executing test runners) could
share. The app-global composition mounts exactly one
`CrossTabEventProvider`; per-subtree provider isolation is not part of the
contract, and a second registration is a misconfiguration the bus surfaces
with a development-only warning.

### `chat.session.deleted` subscriber contract

The delete event carries only the deleted session ID. The subscriber invalidates
the session list and delegates history, workflow, metadata, revision, and
reconciliation cleanup to the shared departure command. The active-session
branch additionally clears chat state and leaves the route; while streaming,
that branch defers departure until the safe terminal point and never recreates
deleted state. Local and cross-tab callers pass the identity and closed
`session-gone` reason through `SessionDepartureProvider` (module
`frontend/src/features/chat/sessions/sessionDepartureManager.tsx`); failed
deletes do not invoke it, and duplicate or other-session calls do not broaden its effects.

### `chat.session.generation-state` generating hint contract

The generation-state event broadcasts a lossy in-flight generation hint with a
causal episode identity (`started`, `heartbeat`, `ended`). Its display-hint
lifecycle, self-clearing owners, and non-canonical boundary are owned by
[Generation Hint Contract](generation-hint.md); envelope payload parsing stays
in the cross-tab service contract above.

The `model.leases.changed` event carries only `{ modelId }`. It is a
loss-tolerant routing hint: the app-global model lease lifecycle performs a
targeted lease projection read and never treats the event as proof of release,
revision, or authorization. Successful acquire, current-tab release, and
release-all publish the hint; failures, `released: false`, and revision
conflicts do not. If the hint is missed, focus, visibility recovery, or a
canonical renewal failure performs the same targeted reconciliation. This
provides eventual recovery at those lifecycle points, not a time-bounded
delivery guarantee to every visible tab.

Feature subscribers perform targeted operations only.

| event area | allowed subscriber effects | boundary |
| --- | --- | --- |
| `auth.login` / `auth.refreshed` | Refetch backend auth state, then target auth cache and refresh timers. | Success hints accelerate backend-authenticated convergence. |
| Auth logout | Immediately target auth cache, user-scoped cleanup, refresh lifecycle, and login navigation. | The intent hint is not backend logout proof and does not require an immediate `/me` verification. |
| Chat | Target session lists, session detail queries, active-route deletion handling, and deferred refetch for streaming sessions. | Streaming tab-local buffers are not overwritten by same-session stale hints. |
| Chat generation | Maintain the display-only generating hint for the episode the payload names; clear it through the self-clearing paths owned by [Generation Hint Contract](generation-hint.md). | The hint is never canonical proof, a data-convergence input, or a mutation gate. |
| Settings | Reload the [`UserSettingProvider`](../../frontend/architecture/settings.md)-owned full setting snapshot after a settings hint or visible/focus recovery. | Hints carry no saved values. The latest-started reload may apply, while dirty page drafts remain tab-local. |
| Global runtime | No broad cache mutation contract. | There is no global cache broadcast that treats every runtime value as shareable. |

Persisted chat mutations for session creation or update, title changes,
message/branch deletion, import, and stream-backed actions (send,
edit-and-submit, resend, regenerate, continuation) publish the
`chat.session.changed` hint after their saved outcome. Explicit session deletion
publishes the separate `chat.session.deleted` event instead. A
`terminal-session-deleted` Stop response is a separate departure path and is not
another name for the cross-tab delete event. Without the change hint, other tabs
showing the same session never learn that a stream terminal produced a new
canonical branch.

Chat history convergence is revision-monotonic. When a local save completes,
the saved result may update an already complete history cache, but it must not
be used to fabricate missing runtime settlement evidence. If the target
history cache is incomplete, the scoped history query is invalidated and
refetched after the save. An in-flight history response that is older than the
accepted cache revision must not replace it; this remains true when a
cross-tab change hint and a local save recovery race.

When a same-session canonical refetch discovers an identity-preserving path of
new descendants below the receiving tab's active latest leaf, a following and
otherwise safe tab may apply that path immediately. Sibling replacement,
existing-node change or deletion, and an unproved relationship preserve the
visible branch and enter the pending presentation flow until explicit apply.
This graph-shape decision is identical for refetches triggered by a cross-tab
hint and for missed-event recovery through visibility or focus. Once a graph
has passed that decision or the user explicitly applies the pending snapshot,
the accepted load may select the canonical latest leaf.

Pending-update placement follows the same ownership boundary. Every pending
snapshot produces a session-wide notice; only a settled comparison that proves
one new sibling path may add a contextual affordance to the matching visible
message header. The event mutation kind never supplies that target. The graph
comparison is a display hint, while session, revision, settlement generation,
and latest leaf remain the apply authority.

### Fetch trigger and settled-data origin are separate contracts

A refetch's trigger reason (route entry, reconnect, visibility, a cross-tab
event, the lightweight probe, this tab's own mutation completion, or Stop) is
scheduling metadata for `frontend/src/features/chat/sessions/chatHistoryReconciliationTrigger.ts`.
It records why a fetch happened and may coalesce to the most recent reason
when several triggers race, but it is never evidence of *why the settled data
changed*. A same-tab action that completes while an unrelated visibility,
focus, or cross-tab event also fires must classify identically to one that
completes with no other trigger in flight.

Settled-data origin is a separate, closed Python `StrEnum` vocabulary
(`PresentationOriginKind` in `filomesa/domain/value_objects/durable_runtime_contract.py`,
generated as `PRESENTATION_ORIGIN_KIND`): `local-proven`, `unknown`, `initial`.
The classifier (`frontend/src/features/chat/facade/presentationOriginContract.ts`)
compares the settled runtime history's owner-scoped `action_settlement` cause
(session, action ID, and action kind, produced by the backend's durable
settlement pipeline) against a tab-local, in-memory, non-persistent action
ledger (`frontend/src/features/chat/sessions/chatLocalActionLedger.ts`) that
production stream callers (send, edit-and-submit, resend, regenerate,
continue, and Stop) register when they admit a control frame. A match is
`local-proven`; the tab's first sync for a session is `initial`; everything
else -- cause absence, a stale or wrong-session/wrong-kind cause, or simply
another tab's action -- is `unknown`. `unknown` is never promoted to a
definite remote classification: the classifier does not read cross-tab hint
presence or absence, `sourceTabId`, `terminal_result` content, selected
message, or action timestamps, and its output is not wired into canonical
identity equality, clock ordering, or the mutation gate. The ledger is
tab-local and non-authoritative: it is never persisted, never published as a
cross-tab event, and starts empty again on every page reload (a fresh reload
is `initial` hydration, not a restored local proof).

Canonical refetch means the runtime history reconciliation path. Session list,
metadata, search, workflow execution logs, and portable export documents are
query or transfer surfaces; they may trigger or inform recovery, but they do
not prove the graph, selected leaf, revision, or settlement generation needed
to apply a canonical message tree.

The [cross-tab singleton export check](../../../scripts/lint/ts/architecture/check-cross-tab-singleton-export.ts)
protects the Provider and bus ownership boundary described here.

Representative browser convergence follows the [E2E policy](../test.e2e.md)
and is covered by the multi-tab suites under `tests/e2e/multi_tab/`.

## Cross-Tab UX Principles

Backend canonical convergence and current-tab visible continuity are separate
UX contracts. Every tab must eventually reconcile auth, persisted chat,
backend-backed settings, and storage-scoped browser state from their
authoritative owners. That convergence does not permit a runtime hint, stale
query row, or missed-event recovery to erase an in-flight or just-finished local
result before the feature owner reaches a safe transition point.

The tab where a user starts an action owns that action's immediate visible
continuity. Composer drafts, edit state, stream buffers, optimistic assistant
text, active-branch intent, modal state, focus, and scroll intent remain
tab-local unless their owner explicitly persists or discards them. Other tabs
may learn about the persisted outcome through targeted invalidation and
canonical refetch, but they do not receive the originating tab's transient UI
state.

Runtime hints may interrupt the current tab only when the owning feature can
prove the interruption is safe for the visible state:

| current-tab state | allowed cross-tab effect | UX boundary |
| --- | --- | --- |
| In-flight stream or mutation with recoverable local content | Mark targeted data stale, defer same-session apply, or schedule recovery. | Do not overwrite buffers, optimistic messages, active branch, or operation state before terminal handling. |
| Just-finished action whose local result is visible but canonical refetch is pending | Reconcile matching backend records, IDs, metadata, revision, and saved proof. | Do not replace the visible tree with an older branch or make a saved result visible only after reload. |
| Stale clean view with no local in-flight or dirty result | Apply targeted refetch, navigation, scoped cleanup, or timer updates. | The refetch result still comes through the feature owner, not a broad cache mutation. |
| Backend reports conflict, deletion, logout, or auth-required state | Stop unsafe mutation, preserve owned dirty or partial state when applicable, and hand off to the route, auth, save-status, or stream owner. | Silent overwrite, session resurrection, and hidden loss of local recoverable content are not allowed. |

Visible success and persisted success must be asserted separately for chat
operations that change the message tree. Backend proof can show that the
operation was saved, but the current tab still has to keep the completed result
visible without requiring a page reload. Conversely, a visible local result
without backend proof must not be reported as saved.

```mermaid
flowchart LR
    Event[Cross-tab or storage event] --> Validate{Known, valid,\nfresh,\nnot duplicate,\nnot same-tab echo?}
    Validate -- no --> Ignore[Ignore without feature-state changes]
    Validate -- yes --> Target[Run targeted subscriber effect]
    Target --> Kind{Effect class}
    Kind -- auth logout intent --> Local[Clear local auth and user state,\nstop refresh, navigate to login]
    Kind -- backend-backed convergence --> Stale[Mark scoped queries stale or schedule recovery]
    Recovery[Route entry, focus, API response,\n/me, query refetch] --> Truth[Verify against backend canonical state]
    Stale --> Truth
```
