# Runtime History

Runtime history is the backend-owned canonical read used to apply durable
settlement to a chat UI. It is separate from session lists, metadata, search,
workflow logs, comparison probes, and portable export/import documents.

## Settled

A settled runtime history response carries the complete authority needed for
frontend canonical apply:

- session identity;
- committed session revision;
- selected leaf or empty selection;
- message graph and workflow history;
- settlement generation;
- an optional durable action settlement cause.

The backend only returns a settled payload after it verifies the initial header,
graph, final header, active-action absence, and selection topology. The
frontend then validates session identity, revision ordering, selection topology,
parent links, cycles, and local generation ownership before the payload can
reach the chat reducer.

### Durable Action Settlement Cause

The canonical settlement header stores a nullable direct reference to the
durable action that produced the current settlement, bound by a composite
`(session_id, action_id)` foreign key so a header can only reference an action
in its own session. A durable terminal write (successful persistence, a persisted
or fallback provider failure, expiry, or a stopped partial) sets this reference in the same
transaction that closes the action; every other settlement transition --
unsettled admission, metadata-only revision advance, initial-selection sync,
and normal graph mutation -- explicitly clears it. `action_settlement` appears
in the response for every durable terminal cause, not only stopped partials;
see [Save Status](../../frontend/architecture/chat/save-status.md) for why its
presence is not by itself Stop-partial saved proof.

The header's action reference is the only lookup authority: runtime history
resolves it with an owner-scoped query keyed on the header's own
`(session_id, action_id)` pair and requires the resolved action to be in a
terminal state with a non-null terminal result. It does not infer a cause from
the selected message, terminal result content, or update timestamps, since
those can each point at a different action after later mutations. A `null`
header reference means legitimate absence -- including all settlements from
before this cause reference existed, since prior rows cannot be recovered from
existing columns and are not backfilled by migration. Any other resolution
failure (a reference to another session's action, a missing action, or an
action that is not terminal) is an internal contract failure, not absence: a
corrupt reference fails closed instead of silently omitting the settlement
cause. The cause is a correlation identifier only; it is never used for
authorization, and session/user ownership continues to be enforced by the
existing runtime history query boundary.

This cutover was additive to the existing optional `action_settlement` field
shape (same fields, wider set of settlements that populate it), so it did not
require a runtime contract version change; a future change to the field's
shape or lookup semantics should re-evaluate that decision against the
[runtime contract version](runtime-contract-version.md) policy.

Settled payloads are the only runtime history values that may update the
message tree, active selection, sibling projection, or revision coordinator.
Stream terminal frames, cross-tab events, storage events, optimistic messages,
persisted-message hints, source/delete hints, and comparison probes may trigger
or prioritize reconciliation, but they are not settled payloads.

## Unsettled

An unsettled runtime history response is intentionally payload-less. It carries
session identity, status, retry timing, and backend-derived minimum delay. It
does not carry messages, workflow history, revision, selection, settlement
generation, or apply capability.

Existing-session views preserve the current tree and active selection while
unsettled. Fresh entries may show a reconciling state, but they do not fetch or
display intermediate message trees. Persisted mutation gates remain closed for
that session until a later settled payload is validated and applied.

The frontend must not reconstruct settled/unsettled meaning from event order,
request intent, stream state, wall-clock timing, or revision comparisons.
Retry timing uses the backend response delay mapped onto the browser monotonic
clock; browser wall-clock changes must not extend or shorten the backend target.

## Comparison Probe

A comparison probe is a lightweight decision surface. It can say that a session
is settled at a revision and settlement generation, or unsettled until a retry
target. It does not carry a message payload, selection, workflow history,
canonical apply capability, or mutation revision capability.

Probe output may tell the frontend whether a full runtime history read is
needed. It must not be committed to the chat reducer or revision coordinator.

## Display Queries

Session lists, session metadata, search results, and operational workflow logs
are display or navigation surfaces. They can update titles, route decisions,
sidebars, search result panels, and diagnostics. They cannot replace runtime
history because they do not prove settlement generation, selected leaf topology,
or graph/revision transaction identity.

Selecting a search result or receiving a cross-tab summary hint must hand off
to the reconciliation owner before a message tree is applied. Operational logs
may display active durable work, but they are not settlement proof.

## Portable Export And Import

Portable history documents use separate schemas and endpoints from runtime
history. Export documents are user-controlled transfer artifacts. Import is a
protected write operation. Neither is a runtime reconciliation payload.

Portable export is built only from a settled runtime projection. If runtime
history is unsettled, export fails with a canonical-history-required outcome
instead of packaging local, partial, or fallback state. Portable document
versions remain independent from runtime contract versions; migrating one does
not grant compatibility for the other.
