# Workflow / Execution and State

Execution semantics are the core workflow contract. They must remain predictable
so user-authored definitions behave the same after refactors.

## Selection Order

For a trigger emission, the runtime selects enabled workflows, extracts matching
events, sorts deterministically, evaluates `when` against the event and that
workflow's resolved input values, executes steps in order, and applies the
control outcome.

Ordering is stable: lower workflow priority first, then workflow ID, then event
ID. A workflow event is evaluated at most once per trigger emission within the
same `run_id`.

## UI Action Selection

`workflow_ui_action` is scoped to the workflow that rendered the interaction.
The runtime evaluates only that owner workflow's matching action events. A click
handler therefore does not need to repeat owner-workflow checks in `when`.

No matching action event clears the owner interaction state. More than one match
is ambiguous and fails according to workflow error policy. This cardinality
behavior is covered by `runtime.ui.test.ts`.

## Stream Execution

Stream triggers are serialized per chat scope, trigger, workflow, and event. If
a new stream event arrives while a matching event is still running, only the
latest event is buffered. When the running execution completes, the latest
buffered event is evaluated.

This keeps long streams responsive without allowing unbounded concurrent
workflow runs.

## State Scope

For non-stream triggers, `vars` and `step_result` are fresh per trigger
emission. For stream triggers, they are retained per workflow-event within the
active stream `run_id` so buffered latest events can observe prior step output.
State is isolated across workflow events and cleared at stream cleanup.

Workflow UI actions should not depend on hidden state from a previous display
run. Data needed after a click should be placed explicitly in the rendered
interaction payload.

`run_id` is a correlation value for an originating chat interaction or stream
lifecycle. It is not a durable workflow identity and must not be treated as a
route key or browser-persisted semantic identifier. `interaction_id` is scoped to
the rendered workflow UI interaction that owns the action event. `step_id` is
scoped to the workflow definition and execution trace. These local IDs may cross
runtime modules and history payloads, but their owning scope must remain explicit
in lint exemptions and docs.

## Control Semantics

Steps may continue, stop the current workflow, pause/resume generation where
allowed, or fail. Event-level error policy overrides workflow-level policy.
Fallback behavior applies only where the step contract defines it.

Control outcomes must be visible in execution history and tests because they
are user-authored automation behavior, not implementation details.

When a workflow step failure crosses the public error boundary, its resolved
policy metadata is serialized in the required-but-nullable
`workflow_error_policy` field. Responses without workflow policy metadata keep
the field with a `null` value, so workflow and non-workflow errors share one
stable generated `ErrorResponse` shape.

## Mutation Rules

Workflow steps may mutate only the runtime fields their contract permits:
request-time chat parameters, request messages, workflow vars, compose input,
or rendered interaction state. They must not mutate persisted backend data
directly from the frontend runtime.

`chat_prompt_config.manual_prompt_template.before_system` is always reflected
in outgoing request messages. When no `system`-role message exists, the
frontend prepends a synthetic `system` message composed as
`before_system + after_system` before sending. This composition is covered by
`requestMessages.test.ts`.

## Templates And Budget

Templates resolve against the runtime context. Missing or invalid references
fail according to validation/runtime policy rather than producing surprising
string output.

Runtime budgets limit automation cost and loops. Guard steps and max-run policy
are part of the safety contract and must be covered by tests.

The limits below are machine-checked against the workflow source of truth:

| limit | value |
| --- | --- |
| max depth | `8` |
| max node count | `128` |
| max logical operands (`and`/`or`) | `16` |
| session run limit | `50` |

## Persistence

Backend stores workflow definitions and execution-history records. Frontend
runtime emits history observations; it does not become the durable source of
truth.

Public workflow-history responses expose execution and step records only. The
internal action-bound append, settlement, and deletion contract is owned by
[Durable Actions](../cross-cutting/durable-settlement-runtime/durable-actions.md).

Runtime history separately exposes settled snapshots or payload-less
unsettled responses; the API contract and persistence tests define those
observable guarantees.

Workflow execution history and UI notification history are separate contracts.
A workflow notification step can produce a session-local UI notification through
the frontend notification domain, but that notification message body is not a
durable execution-history payload.

## URL Synchronization

Workflow-related URL state is a launch/synchronization boundary for chat, not a
general persistence layer. See frontend routing docs for URL ownership.
