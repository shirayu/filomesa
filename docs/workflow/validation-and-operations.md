# Workflow / Validation and Operations

Workflow validation protects user-authored automation from drifting away from
runtime behavior.

## Schema Version Policy

The accepted schema version is explicit. Unknown or unsupported versions are
validation errors, not warnings. Accepting a future version requires migration or
compatibility logic before it is allowed.

Version 4 inputs are validated by the backend model. Select defaults must match
declared options; boolean defaults must be JSON booleans; text defaults must
satisfy their UTF-16 length bound, and single-line text rejects line breaks.
`visible_if` compares a different select input with one declared option value.
When an input is hidden, its effective value remains its declared default.
Expanded input values stay in the runtime context and are not written to
execution history.

## Validation Ownership

Backend Pydantic models are the authoritative contract for the workflow
envelope: schema version, IDs, triggers, step types, `when`, error policy,
inputs, and `params` being a JSON object. Frontend editor/import validation may
provide faster feedback for these fields but must not define a separate
contract. When frontend and backend validation of these fields disagree, the
backend wins.

Per-step params are the exception. The frontend runtime owns their shape and
validation, and the backend checks them only for the steps listed in
[Step Parameters](./json-contract/step-params.md#ownership). A workflow can
therefore pass backend save validation and still be rejected by frontend
validation or at run time.

CI lint covers file-safety and sample-policy checks that are stricter than
runtime save validation.

## Invalid Stored Workflows

Listing workflows is partial-success by design. Valid definitions should remain
available even when some stored definitions are invalid. Invalid records should
be repairable or removable through normal user flows where possible.

Repair flows should preserve the raw stored JSON where possible. Updating or
deleting an invalid record should not require fully materializing it into a valid
workflow first.

## Vocabulary Rollout

Vocabulary moves through documented status: planned, defined but disabled, and
implemented. Only implemented vocabulary is accepted by standard validation and
generated authoring metadata.

## Lint And Test Split

Static validation checks shape, IDs, enum values, JsonLogic safety, gate-level
restrictions, and sample-file policy. Runtime tests cover ordering, state scope,
single-flight/coalescing, guards, request patches, UI actions, and execution
history.

Docs should name the policy and owning check rather than duplicating every
current validation code.

## Errors And Retry

Workflow failures use canonical application error codes. Retry is allowed only
for operations that are idempotent or explicitly designed to tolerate duplicate
attempts. UI repair paths should preserve user JSON where possible.

The current automatic retry contract is intentionally narrow: only
`step.run.llm_task` retries normalized external API failures. Validation errors,
workflow/control errors, provider configuration errors, guard/UI/control steps,
and unsupported vocabulary are non-retryable.

Retry is bounded to three total attempts for a step execution. Each LLM API
attempt consumes the shared `runtime.llm_call_budget`, including failed attempts
that are retried. Retry runs before workflow `on_error` and before the
`step.run.llm_task` fallback; after retry exhaustion, step fallback applies first
when present, otherwise the effective error policy applies.

## Observability

Execution history records should explain what ran, which step failed or
produced control, and enough timing/error context to debug user-authored
automation. They must not persist secrets or arbitrary provider payloads.

Diagnostics and persisted history should prefer stable identifiers and
application error codes over raw provider exception classes or transport error
strings. Do not log or persist prompt full text, user input verbatim, API keys,
tokens, personal information, or template-expanded sensitive data.

## Security Guardrails

Workflow JSON is untrusted input. Validation must reject arbitrary code
execution, non-allowlisted JsonLogic operators, unsafe templates, and unsupported
mutation targets. Frontend runtime must execute only generated/validated
vocabulary.

## Generated Contract Policy

Backend workflow models generate TypeScript types and runtime constants for the
frontend. Contract changes start at the backend source of truth, then regenerate
frontend artifacts and fix compile/lint failures.
