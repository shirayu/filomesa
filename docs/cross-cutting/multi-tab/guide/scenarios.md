# Multi-Tab Scenarios

These walkthroughs show how the contracts behave from two tabs in the same
browser profile. They are examples for learning, not exhaustive endpoint or
implementation inventories.

## Logout In Another Tab

1. Tab A logs out through the auth lifecycle owner.
2. The owner clears local auth state and registered user-scoped browser storage,
   advances and stops the refresh lifecycle, and publishes an auth logout hint.
3. Tab A's owner dispatches and awaits the backend logout request, then moves
   Tab A to login after the request settles, whether it succeeded or failed.
4. Tab B receives the hint and immediately applies the same local cleanup and
   login navigation. It does not run `/me` before applying the logout intent.
5. Backend request success or failure does not roll either tab back or publish a
   second hint; repeated cleanup and login navigation are idempotent.
6. If the hint is missed and backend logout succeeds, Tab B still converges on
   the next API response, route entry, visibility recovery, or `/me` check.

The hint is intentionally thin. It means logout was requested in this browser
profile, not that backend logout succeeded, and it does not carry credentials,
session authority, or the reason for logout. The backend request remains
required, while later protected recovery preserves backend authority.
If Tab B misses the hint and backend logout also fails, the loss-tolerant
contract has no durable intent to replay: Tab B remains governed by the
still-valid backend session. A profile-wide guarantee for that combined failure
would require a separate durable marker, epoch, or retry policy.

## Refresh Coordination Race

1. Tabs A and B both decide the browser session may need refresh.
2. The auth recovery service tries to coordinate with Web Locks when available,
   otherwise with a bounded localStorage lease.
3. The winner performs the refresh. The lifecycle owner handles the success and
   publishes a refresh hint.
4. The waiting tab verifies backend state instead of assuming the event payload
   is truth.
5. If the lock holder disappears, lease expiry and later backend verification
   recover the browser session state.

The refresh lock reduces token-rotation races. It is not the security or
correctness boundary; backend session verification remains authoritative.

## Saved Chat In Another Tab

1. Tab A saves or completes a persisted chat action.
2. The backend checks `expected_revision`, persists the change, returns saved
   evidence, and returns the next revision baton.
3. Tab A commits the baton through the allowed revision commit source and
   publishes a `chat.session.changed` hint.
4. Tab B receives the hint and targets the affected session list or active
   session detail.
5. Tab B refetches or reconciles from backend canonical state. It does not copy
   message content from the event.
6. If the hint is missed, stale query refetch, focus, route entry, or later
   runtime-history reconciliation still converges.

The other tab gets faster awareness from the hint, but correctness comes from
the backend response it reads after the hint.

## Same Session Conflict

Assume two tabs both observed revision `3`.

1. Tab A saves first. The backend accepts `expected_revision: 3`, writes the
   change, and returns revision `4`.
2. Tab B saves from its stale view. It still sends `expected_revision: 3`.
3. The backend sees the current revision is `4`, rejects the write, and returns
   `SESSION_REVISION_CONFLICT`.
4. Tab B preserves its local dirty or recoverable state, reports the operation
   as not saved, and refetches canonical state to receive a new baton.
5. The user can decide how to apply the local intent after seeing the latest
   backend state.

Conflict is a successful defense against silent overwrite. Frontend code must
not hide the conflict by predicting the newer revision and replaying a changed
payload.

## Stream While Another Tab Changes The Session

1. Tab B is streaming an assistant response. The stream buffer and optimistic
   assistant text are tab-local.
2. Tab A changes or deletes the same persisted session and publishes a chat
   hint.
3. Tab B may mark targeted data stale, but it does not overwrite the streaming
   buffer or optimistic assistant text.
4. The chat owner defers same-session apply until the stream reaches a terminal
   state.
5. After terminal handling, Tab B reconciles from backend canonical state or
   navigates away from deleted state through the owning route/chat surface.

The rule is visible continuity first, canonical convergence at a safe
transition point.

## Stop Or Partial Stream Recovery

1. A stream may stop with saved partial content, discarded partial content, a
   provider failure, a transport failure, or a persistence conflict after text
   was generated.
2. The terminal action owner classifies the outcome before side effects run.
3. Generated content that is recoverable must not be silently discarded because
   a persistence conflict happened after generation.
4. The owning tab finalizes stream UI, clears buffers when appropriate, records
   saved or not-saved proof, and registers revision recovery when the next safe
   mutation requires a canonical baton.
5. Durable Stop and settlement details are resolved through runtime-history
   reconciliation, not through copying another tab's stream buffer.

Use [Streaming And Abort Recovery](../streaming-recovery.md) and
[Durable Settlement Runtime](../../durable-settlement-runtime/README.md) for
the owner contracts behind this scenario.

## No Event Delivery

Imagine BroadcastChannel and native `storage` events never reach another tab.

| Area | Recovery path |
| --- | --- |
| Auth | API responses, `/me`, route entry, and the explicit auth visibility-recovery hook. |
| Refresh | Backend verification, bounded lease expiry, and the explicit refresh-retry visibility hook. |
| Settings | Setting reload from the explicit visibility/focus recovery hook. |
| Chat reading | The explicit chat visibility/focus recovery owner, route entry, and runtime-history reconciliation. |
| Chat writing | Backend `expected_revision` checks reject stale writes. |
| Streaming | Terminal action and later canonical reconciliation preserve local recoverable content. |

The user may wait longer to see another tab's change, but persisted correctness
does not depend on event delivery.
