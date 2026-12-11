# Frontend / Architecture / Local Storage

Browser persistence is a shared boundary. Use the storage service and
`STORAGE_KEYS`; direct `localStorage.*`/`sessionStorage.*` access and raw storage-key strings are
not allowed.

## Contract

- storage keys are centrally registered with their local/session area;
- each key has registry metadata for scope, logout behavior, and tab sync
  behavior;
- values are parsed and validated at the boundary;
- corrupt values degrade gracefully to defaults or a repair path;
- logout clears user-scoped persisted state;
- sensitive credentials are not stored in localStorage.

Persisted frontend state is for UI continuity, not a replacement for backend
state. Anything authoritative across devices or sessions belongs behind an API.
Personal settings are authoritative backend state: route drafts, dirty
markers, and discard confirmations may exist in memory while editing, but saved
setting values must not be mirrored into localStorage as a second source of
truth.

In particular, chat model grouping, favorite-first ordering, and filter/sort
state belong to the server-backed `UserSetting.chat_model_view` contract.
The chat selector may keep an optimistic in-memory draft while a mutation is in
flight, but it must not read or write retired chat setting keys in browser
storage.

The storage registry classifies only values that are intentionally persisted in
localStorage. `application-scoped` values describe shared app chrome continuity,
`device-scoped` values describe browser/device UI continuity, and `user-scoped`
values describe local UI state derived from the current authenticated user's
activity. Logout cleanup is targeted: user-scoped values are cleared, while
application-scoped and device-scoped values are retained. The chat composer
text draft is user-scoped session state: it can survive a same-tab hard reload,
is cleared on logout or when its setting is disabled, and is never a source
for backend or cross-tab state.

Pinned workflow IDs are user-scoped local UI preference. They use silent tab
synchronization; workflow input values and per-chat enabled overrides are
memory-only and are not storage keys.

Tab synchronization is an explicit registry contract. Keys marked `notify` may
update mounted UI from native `storage` events in another tab. Keys marked
`silent` may persist across refresh/browser restart, but another tab's native
`storage` event must not immediately mutate mounted UI. Runtime cross-tab
transport sentinels and refresh lease locks are service-owned private keys; they
are allowlisted separately from user-facing persisted UI state and are not
members of `STORAGE_KEYS`. The cross-tab sentinel carries only bounded runtime
hints; stale or far-future envelopes are ignored by the transport service before
feature state can change.

Notification history is intentionally not a browser-persisted contract. The
notification domain keeps event bodies in session-local memory, while
notification behavior settings are backend-backed user settings. Adding
local notification history persistence would require a new storage key,
redaction policy, capacity limit, and logout behavior before implementation.

Retired storage keys are not compatibility inputs. They are not registered,
read, migrated, or removed by current features. New code must use a current
`STORAGE_KEYS` entry; a stale browser key has no effect until a separately
reviewed product migration gives it an explicit meaning.

## When To Add A Key

Add a key only when the value must survive refresh/browser restart and cannot be
derived from backend state. Add registry metadata next to `STORAGE_KEYS` and
choose its storage area, scope, logout behavior, and tab sync behavior before
using the key. Session-area draft recovery is intentionally limited to normal
hard reloads; cloned tabs and SPA navigation are not absolute guarantees.

## Verification

Lint enforces the shared storage API. Tests should cover parse failures and
logout semantics for new persisted state. Registry coverage tests ensure every
public storage key has metadata and that service-owned private keys stay outside
the public storage registry. Hook tests cover whether native `storage` events
notify mounted UI for a given tab sync behavior.
