# Steps

Steps are the only workflow mechanism allowed to produce runtime effects.
Generated constants own the exhaustive step vocabulary.

`step.set.title_override` returns a fixed title candidate for automatic
conversation title generation. Its `title_format` accepts literal text and the
`{date}` token, expanded from the workflow runtime clock's UTC date. The result
flows to the existing title persistence owner; it does not mutate session state.
Manual title candidate generation ignores this result.

## Step Categories

The current contract includes steps for request/chat parameter patches, variable
assignment, request message updates, control flow, LLM sub-tasks, text
transforms, guards, UI interactions, compose input updates, extraction, and user
notifications. Use generated constants for exact step names. Params are not
generated; see [Step Parameters](./step-params.md#ownership) for where their
shape and validation live.

Adding a step is a contract change that requires backend model updates,
generated frontend artifacts, runtime implementation, validation, and tests.
Changing a step's params requires updating the frontend validation and runtime,
plus the backend validator when that step has one.

`step.set.provider_options` emits only request-scoped options from its closed
parameter contract. Provider adapters own translation to SDK arguments; the
workflow vocabulary does not expose SDK wrapper fields.

## Common I/O

Each step receives validated runtime context and returns a structured output,
patch, control result, or error. Steps should not mutate arbitrary runtime state
outside their declared patch/output contract.

## Error Policy

Step-level failure is interpreted through fallback behavior and event/workflow
`on_error` policy. Precedence must remain deterministic and covered by runtime
tests.

Workflow fallback is business control flow for a failure in the current step
contract. It is not a compatibility shim: a workflow must not use fallback
handling to accept retired step names, parameter shapes, or persisted payloads.
Those changes require an explicit schema and migration contract.

## UI Step Boundary

`step.ui.show_interaction` renders workflow-owned interaction state through the
chat UI. It should not become a generic component injection mechanism. New UI
capabilities require schema, validation, runtime, and frontend rendering changes.
