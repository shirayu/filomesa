# Frontend Reconciliation

Frontend reconciliation is the session-scoped operation owner that turns
runtime history reads into safe requests for canonical apply. It coalesces
triggers, owns retry timing, validates transport outcomes, and hands settled
payloads to the downstream tree and revision owners.

## Triggers

Route entry, reconnect, document visible, cross-tab reconcile events, settlement
probes, unsettled retry timers, mutation completion, and Stop completion may
trigger reconciliation. They pass a closed trigger reason to the facade. They
do not directly invalidate, refetch, apply a message tree, or commit revision
state.

When an unsettled probe overlaps a local stream, recovery waits for that stream
to terminate and then preserves the `local-stream` trigger through the
runtime-history query. The page apply owner uses this provenance to apply the
settled terminal snapshot and clear the just-finished guard, including when the
terminal action failed at the provider.

The facade owns at most one in-flight read, one deferred latest trigger, and one
next-deadline timer for a session. Session departure, unmount, a newer local
generation, owner cancellation, or an upgrade handoff cancels the episode before
late results can reach apply owners.

The query boundary propagates its `AbortSignal` to runtime history, session
metadata, and workflow-history reads. Deletion or departure cancels those reads
before mutation admission and treats any late transport result as an owner
cancellation. A transport `404` that is observed as a session-gone result is
handed to the route/session owner, not reported as an actionable query failure.
If deletion itself fails, the deletion mutation owner invalidates the canceled
session-scoped reads so active consumers can recover canonical state instead of
remaining idle after the optimistic cancellation.

## Transport Outcomes

The transport adapter classifies each attempt into a closed outcome:

| Outcome | Meaning | Owner handoff |
| --- | --- | --- |
| Settled payload | Valid runtime history payload | Request canonical apply |
| Unsettled payload | Backend says payload is not yet stable | Schedule bounded retry |
| Transient failure | Network, timeout, rate limit, or server failure | Retry until the episode limit |
| Auth required | Unauthorized or forbidden read | Auth lifecycle owner |
| Session gone | Owner-scoped absence | Route/session owner |
| Upgrade required | Runtime contract version mismatch | App-global runtime contract owner |
| Contract failure | Invalid discriminator, field, identity, topology, or non-upgrade 4xx/conflict | Chat contract/error owner |
| Owner cancelled | Stale generation, hidden state, departure, unmount, new stream, or Stop start | No downstream handoff |

Runtime contract mismatch must stay upgrade-required. It must not be collapsed
into a generic contract failure, because the app-global owner has to close
persisted mutation gates and dedupe reports for the running version.

## Retry And Priority

A reconciliation episode uses bounded attempts. Local transient delays are
backed off, and backend-provided minimum retry timing is honored as the lower
bound. Trigger storms coalesce rather than creating parallel reads: an in-flight
trigger replaces the deferred latest trigger, and a trigger during a timer
cancels the timer and starts the next attempt in the same episode.

Within the same turn, owner cancellation wins before terminal handoff, completed
in-flight result, deferred trigger, and timer consumption. Settled apply,
terminal handoff, or owner cancellation destroys the episode; only a new
explicit trigger can start a new episode.

## Apply Acknowledgment

The facade does not commit tree, selection, or revision state by itself. Before
it hands a settled payload to the page history owner, it creates the exact
identity and episode generation for that attempt and passes both through a
typed `RuntimeHistoryApplyContext`. The owner validates the settled payload
against that context, the current session, local generation, graph topology,
and accepted handoff, then either commits tree and active selection as one
reducer transaction, or hands the settled identity to the pending-presentation
snapshot when the safety gate defers to explicit user apply. Both are real,
acknowledged transitions the owner took for that exact identity; only a stale
identity superseded before either transition could happen is not.

The owner returns a closed `ReconciliationAckResult` union, never a boolean or
an optional identity: an accepted `applied` result carries the exact settled
identity and episode generation it committed; an accepted `pending` result
additionally carries the exact identity handed to the pending-presentation
snapshot; a rejected result carries a closed reason (`stale`,
`owner-missing`, or `contract-conflict`) plus the same identity/generation it
is refusing. The facade discards any ack whose identity or generation does not
match the context it created for that attempt, whether or not the ack claims
acceptance. Only an exact `applied` disposition may advance the facade's
applied-generation bookkeeping.

The revision coordinator may commit the runtime-history revision only through
the shared exact-acceptance port, which re-checks the caller's identity
against that same context before committing; a hand-off to pending
presentation leaves the revision uncommitted until the later explicit apply
proves its own identity through the same port. If validation, tree apply,
pending hand-off, and acknowledgment all fail for an identity, the revision is
not committed and the mutation gate is not reopened.

## Mutation Gate And Late Results

The gate contract and its availability projection are owned by
[Chat Persistence](../../frontend/architecture/chat/persistence.md#persisted-mutation-gate).
For this reconciliation path, unsettled history, upgrade-required handoff,
unknown revision recovery failure, and failed canonical apply keep it closed.

Late cache or transport results after abort, unmount, session departure, hidden
state cancellation, a newer local mutation generation, or an upgrade-required
handoff are non-effects. They must not change the tree, active selection,
revision coordinator, saved proof, or mutation gate.

Cross-tab events and query cache rows remain runtime hints. They can request
facade work, but they never carry enough authority to bypass transport
validation, canonical apply acknowledgment, or the revision coordinator.

The facade owns a small session-scoped read-only projection for gate-only
recovery. Its start, finish, stall, resume, and clear ports are internal
producer boundaries; the React adapter only subscribes to the immutable
`recovering` snapshot, whose phase is `in-progress` or `stalled`. Exact accepted
`applied`, accepted `pending`, and terminal outcomes clear that projection.
Owner cancellation, and a stale acknowledgment of the current episode, move it
to `stalled`: no recovery is running, the mutation gate stays closed, and the
presentation must not claim loading. Results of a superseded or cancelled
generation never change the projection beyond that stall, so a newer request
keeps its `in-progress` state. Accepting a new recovery request resumes a
`stalled` snapshot to `in-progress`, even with the same trigger reason. Session
departure removes the projection. The gate open/close contract is unchanged;
restarting a stalled recovery is owned by the recovery triggers, not by the
projection. Owner cancellation also completes the episode's retry wait so the cancelled
episode ends and a later request starts a fresh fetch. Pending presentation is
owned by the existing `Apply` indicator and takes precedence over the gate-only
status at the page boundary.
