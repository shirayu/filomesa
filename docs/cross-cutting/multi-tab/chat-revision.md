# Multi-Tab / Chat Revision Ownership

Persisted chat mutations use backend optimistic concurrency. Existing-session
mutations send the revision the caller observed as `expected_revision`; stale
mutations fail with a stable conflict instead of silently overwriting another
tab. New session create and existing session update have distinct request
shapes, so an update cannot fall back into session resurrection.

The frontend revision coordinator (module
`frontend/src/features/chat/sessions/chatSaveCoordinator.ts`) is a runtime
mutation gateway, not a second source of truth. It may commit revisions only
from backend success responses, persisted stream metadata, settled runtime
history responses, owner-scoped session metadata responses, terminal stop
settlement responses, and create/import success responses. React state,
React Query rows, session-list rows, dialog props, cross-tab event payloads, and
raw revision getters are display or invalidation hints. They must not become
mutation revision sources.

A settled runtime history response is a validated snapshot from the durable
runtime history owner, not a display-query result. It may advance the revision
baton and reopen the closed mutation gate only after the reconciliation facade
accepts the snapshot. A terminal stop settlement response commits only when the
stop response carries that settlement proof. See [Runtime
History](../durable-settlement-runtime/runtime-history.md) for the settled
boundary.

Cross-tab hints and revision conflicts close the session mutation gate; only an
accepted settled apply reopens it. [Chat Persistence](../../frontend/architecture/chat/persistence.md#persisted-mutation-gate)
owns the gate's display projection and its use by current-chat controls.

While a gate is closed, recovery is either running or waiting for its next
trigger; it is never abandoned. The triggers are the gate-close notification,
the cross-tab session-changed event, visible-tab return or focus, and the
periodic visible probe, which re-closes a still-closed gate and so restarts a
stalled recovery. A hidden tab or a session that is not selected waits for
visibility or reselection instead of recovering in the background. Cancelling
a recovery discards its retry wait and ends that episode, so a later trigger
always starts a fresh fetch rather than queuing behind a dead one. Restart
responsibility stays with these existing triggers; no separate restart
manager owns it.

The [error-code contract check](../../../scripts/lint/py/contracts/check_error_codes.py)
owns the generated application-error vocabulary used when revision recovery
reports a stable backend outcome.

The coordinator owns a per-session queue separately from expected-revision
lookup. Revision recovery tasks may enter the queue while the current revision
is unknown, but persisted mutation requests must obtain or recover a known
revision before reaching the backend. A successful mutation response is the
baton for the next persisted mutation in the same user action; callers must not
predict revisions by adding offsets.

Backend use cases and repositories own the persisted mutation proof. Repository
commands use owner-scoped conditional writes that include resource ID, owner ID,
and expected revision in the same database condition. Persisted message retry
or no-op success requires both message payload identity and the aggregate
revision retry window. Message ID existence alone does not prove an idempotent
retry, and frontend code does not decide retry/no-op correctness.
Backend persisted mutation executors decide which mutation IDs may use
retry/no-op, simple conflict, create-only, or internal maintenance item outcome
semantics. Every executor call binds the policy ID to its caller, persisted
step, and evidence source before performing the revision strategy. The frontend
coordinator may react to backend results and revision batons, but it must not
duplicate that policy matrix.

The caller field records a backend-observable route adapter or action, not a
physical browser or CLI process. Clients that use the same session-save route
therefore share one caller value; a dedicated import adapter remains distinct.
This provenance is injected behind the public request boundary.

Frontend recovery visibility consumes backend proof instead of recreating it.
For streaming persistence, backend metadata owns the saved proof. The frontend
may consume generated step-keyed evidence to decide whether the required
persistence steps for a UI outcome completed, but saved proof also requires
current-session evidence and action target binding. Returned `message_id` and
`deleted_source_message_id` values are checked against the message or source the
UI action reserved or saved; request intent or an optimistic ID alone is not
proof. The frontend must treat `mutation_id`, `conflict_policy`, `caller_kind`,
and `replayed` as backend/debug facts rather than UI branching inputs. If a
required persisted step fails after another step has succeeded, the originating
chat surface keeps the local result visible but reports the action outcome as
not saved. A stream being finished, notification success, or Promise resolution
without matching evidence is a local completion signal, not a persisted-save
proof. Persisted step evidence is the source for saved status and revision baton
commits. Source-delete reconciliation additionally requires
backend-persisted deleted-source proof when the source message no longer exists
during an idempotent replay.

Save and title responsibilities stay separate. Existing message persistence is
owned by the save/update message contract. Title changes use the title update
contract and its own revision-conditioned mutation. A create request may carry
an initial title; an existing save request must not silently carry or drop title
intent.

The revision sources and owner boundaries in the table below are part of the
cross-tab compatibility contract. Changing them requires updating the owning
contract, generated artifacts where applicable, and independent checks; it is
not a documentation-only rename. See the [multi-tab compatibility boundary](README.md#compatibility-boundary).

| revision concern | owner | contract |
| --- | --- | --- |
| Persisted mutation conflict check | backend use cases and repositories | Existing-session mutations send the observed `expected_revision`; stale mutations fail with a stable conflict instead of overwriting another tab. |
| Request shape | API contract | New session create and existing session update are distinct, so an update cannot fall back into session resurrection. |
| Runtime mutation gateway | frontend revision coordinator | Commits revisions only from backend success responses, persisted stream metadata, settled runtime history responses, owner-scoped session metadata responses, terminal stop settlement responses, and create/import success responses. |
| Display and invalidation hints | React state, React Query rows, session-list rows, dialog props, cross-tab payloads, raw revision getters | These values must not become mutation revision sources. History cache convergence is revision-monotonic: a lower settled snapshot cannot replace an accepted newer snapshot, and an incomplete cache is recovered through a scoped canonical refetch. |
| Per-session ordering | frontend revision coordinator | Queues per session separately from expected-revision lookup. Persisted mutation requests must obtain or recover a known revision before reaching the backend. |
| Baton handoff | backend success response | A successful mutation response is the baton for the next persisted mutation in the same user action. Callers must not predict revisions by adding offsets. |
| Persisted retry/no-op proof | backend mutation executor and repository command | Explicit policy/caller/step/source context selects the primitive, then owner-scoped conditional writes include resource ID, owner ID, and expected revision. Persisted message retry or no-op success requires both message payload identity and the aggregate revision retry window. |
| Branch graph deletion | backend branch-delete use case and repository command | The frontend sends one target and an expected revision. The backend derives canonical sibling roots and unique descendants, so a stale frontend sibling list never becomes the delete set. The graph command and one revision bump commit or roll back together. |
| Stream saved proof | backend stream metadata | Step-keyed evidence proves required persisted steps. The frontend consumes step evidence and target IDs, not backend policy IDs, to derive saved UI status. |
| Message and title separation | save/update message contract and title update contract | Existing message persistence and title changes stay separate. Create may carry an initial title; existing save must not silently carry or drop title intent. |
