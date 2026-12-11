# Workflow / Concepts and Model

Workflow is the chat automation layer. It uses declarative definitions so
behavior can change without adding ad-hoc UI conditionals.

## Scope

Current runtime scope is chat-only. Workflow execution happens in the frontend
for chat interactions. Backend owns definition validation, persistence, import
/ export, and execution-history storage.

Out of scope:

- backend-side workflow execution;
- non-chat workflow domains;
- arbitrary code execution;
- browser persistence of execution history as the source of truth.

## Core Model

A workflow definition contains one or more events. Each event has a trigger,
optional `when` condition, ordered steps, and error policy. Runtime execution
creates fresh context for a trigger emission and passes `{ event, vars,
step_result }` through evaluation and steps.

`run_id` is a runtime correlation key for one originating chat interaction or
stream lifecycle. It is not part of the persisted workflow definition.

`chatScopeId` is a frontend runtime key for stream single-flight control.
Persisted execution history uses backend session identity instead.

## Responsibility Boundaries

- Definitions are persisted JSON contracts validated by backend Pydantic models.
- Frontend runtime evaluates triggers, `when`, steps, control outcomes, and
  request-time patches.
- Generated TypeScript types/constants are the frontend source for vocabulary
  and contract shapes. Per-step params are not generated; the frontend runtime
  owns their shape (see
  [Step Parameters](./json-contract/step-params.md#ownership)).
- Workflow UI steps may render interaction state, but they do not own arbitrary
  chat internals.

## `when` Constraints

`when` is for condition testing only. Transformation belongs in steps. It may
read `event`, `vars`, `step_result`, and declared workflow `inputs`; no other
namespace is available.

JsonLogic operators are allowlisted. Validation and evaluation fail closed:
invalid expressions evaluate as `false` and skip the event.

## Naming

Workflow IDs are stable persisted identifiers. Event and step IDs are
definition-local identifiers used for ordering, results, diagnostics, and repair
paths. Renaming IDs can be compatibility-impacting when execution history,
samples, or user-authored JSON refer to them.

Workflow identity has separate persisted and local scopes. `WorkflowId` is the
global persisted workflow identity and uses the generated semantic type at API,
route, event, and storage boundaries. `WorkflowEventId` and `ExecutionId` are
backend workflow contracts but do not generate frontend brands because they are
definition-local labels or execution-history diagnostics rather than stable
frontend routing, mutation, or browser-persistence keys.

Step IDs, interaction IDs, run IDs, and launch-selection IDs stay as scoped raw
strings in the frontend runtime. Lint exemptions must name the scope, such as
workflow-step-local, workflow-interaction-local, workflow-run correlation,
workflow-execution-history correlation, or workflow-launch selection. A broad
workflow-local exemption is not the contract; adding one should be treated as a
signal to classify the identifier before expanding frontend semantic brands.

## Deferred Topics

Multi-domain workflow execution and multi-agent/multi-LLM dialogue are planned
design areas only. Do not document them as accepted contract until validation
and generated vocabulary support them.
