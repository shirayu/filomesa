# Durable Actions

Durable actions are the backend authority for chat work that can outlive a
single browser tab, HTTP response, or stream process. They bind the requested
graph change, action kind, target identity, revision, fallback selection, and
runtime write epoch before provider work receives authority to run.

## Admission

Each session may have at most one active durable action. Admission is serialized
by the same session aggregate boundary used by protected mutations. An action
open and any initial graph mutation commit in one transaction, or both roll
back. A provider call never starts from a request that only saved part of the
initial graph.

History-blocking actions advance the session once when opening the user-side
graph change. Tree-stable actions open under the current graph and revision.
Only terminal assistant persistence, including a persisted provider failure,
advances the revision after open. Fallback and expiry settlement use the opened action's stored fallback instead
of inventing a new selection.

Target binding is validated against the canonical session graph before the open
record is written: source and parent roles and relations must match, and the new
assistant identity must be unused. Ordinary revision-bumped mutations cannot
advance while an active durable action exists.

Retry admission resolves the user-owned request correlation before considering
the proposed action ID. A retry with the same correlation must reach the same
persisted action binding. A retry with the same correlation and different
binding is a conflict, not a second provider authority.

## Lifecycle

Open, claim, renew, stop request, terminalize, expire, and owner-scoped session
delete are protected lifecycle commands. Each command proves the authenticated
owner, session, action identity, monotonic fence where applicable, bound
revision, deadline, and write epoch in the same conditional mutation that
changes state.

Deadline decisions use the database execution clock. Equality belongs to
expiry, not claim, renew, or terminalize. Wrong state, wrong fence, wrong
revision, wrong owner, wrong epoch, or late terminalization fails closed and
rolls back the transaction.

Workflow execution rows written during a stream are action-owned. They carry
the action and fence, and workflow append, terminalization, expiry, and owner
deletion share one ordering: a late append is rejected and deletion removes all
runtime rows. Runtime
history consumes settled workflow rows only after the action and settlement
headers prove one coherent snapshot.

## Settlement

Settlement is a closed transition from terminal input and action effect to
backend canonical history. Terminal settlement writes the action result and
header atomically, only with active proof and an unsettled header generation. It does not depend on frontend hints, local stream
buffers after process loss, or display-query results.

Provider completion and valid stopped partials persist an assistant message,
select it, and advance the opened revision once. No-content stop, departure
without valid content, and expiry settle to the post-open graph plus stored
fallback for history-blocking actions, or leave the tree-stable graph
unchanged. Terminal persistence failure keeps recovery
authority with the active action until lease expiry can settle deterministically.

A provider failure persists its assistant message the same way, with the output
received so far (possibly none) and the
[failure diagnosis](../../backend/architecture/providers/stream-wire-contract.md#generation-failure),
in the transaction that closes the action. It never deletes a continuation source, even when the
request asked for deletion after success. When that message cannot be saved, the
action settles to the stored fallback instead and the history records no
failure. A failure observed before a stop or disconnect stays a failure.

Fallback is revalidated while the recovery owner holds the graph lock. A
mismatch in an existing session's terminal proof is a fatal runtime cause. If
the session has been deleted concurrently, expiry reports the normal persisted
state conflict instead. The supervisor receives only the fixed fatal identity,
never chat payload or settlement content.

Durable settlement fallback is failure control within the current action
contract: it selects the persisted post-open graph when terminal work cannot
produce a new assistant result. It is not a compatibility shim and must not
interpret an older action, revision, or settlement payload shape.

## Settlement Cause Binding

The canonical settlement header (see
[Runtime History](runtime-history.md#durable-action-settlement-cause)) binds a
nullable direct reference to the durable action that produced the current
settlement, scoped to the same session by a composite foreign key. Every
durable terminal write -- persisted success, persisted or fallback provider
failure, expiry, and stopped partial -- sets this reference atomically with the action
close; admission of a new action and every non-durable settlement transition
(metadata-only revision, initial-selection sync, normal graph mutation) clear
it in the same transaction. The reference is a correlation identifier, never
an authorization input.

Settlements from before this reference existed, and any settlement produced
by a non-durable path, read back as cause-absent (`null`); migration does not
attempt to reconstruct a prior cause from existing columns. A non-null
reference that does not resolve to a terminal action in the same session is an
internal contract failure, not absence -- runtime history fails closed rather
than silently treating a corrupt reference as "no cause."

## Source Of Truth

Generated API contracts, semantic fixtures, state-machine acceptance artifacts,
and the owning repository checks define the exhaustive action kinds, lifecycle
rows, and settlement products. `tests/fixtures/durable_settlement_cause/terminal-path-inventory.json`
is the independent inventory of valid action-kind x terminal-path combinations
for settlement cause proof; it and its real-database consumer test are the
owners of that population, not this document. This document records the
stable boundary: durable action state is backend truth, provider execution is
not authority, and frontend apply waits for explicit settlement proof.
