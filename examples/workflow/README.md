# Workflow Samples

This directory contains sample workflow definitions grouped by trigger family.

## Directories

### `before_stream_start/`

Samples for `trigger.chat.before_stream_start`.

Use these when you want request-time automation such as:

- applying language and prompt-shaping defaults before a request is sent
- appending lightweight reminder messages to the outgoing request
- applying request-context patches before a request is sent
- branching by request source kinds like edit, regenerate, continue, and title generation
- changing chat parameters or prompt strategy before generation starts

See [before_stream_start/README.md](/repo/examples/workflow/before_stream_start/README.md).

### `ui/`

Samples for chat UI interactions, including the `events[]` structure for combined UI display and action handling.

Use these when you want session-scoped notices or workflow-owned UI action handling such as:

- showing guidance when a chat is opened
- pre-filling the composer from workflow UI actions
- showing toast notifications from chat lifecycle events
- demonstrating confirmation buttons and advanced stream flow-control samples
- transforming and extracting values from completed stream payloads

See [ui/README.md](/repo/examples/workflow/ui/README.md).

## Coverage

The sample set is also used as a contract coverage fixture for workflow triggers, steps, and supported UI interaction pairs.

- `task lint:contracts:workflow` validates each workflow JSON file.
- `task test:workflow:coverage` verifies that the sample set covers every current workflow trigger, step type, and supported UI pair.
- `task test:workflow:coverage` writes `coverage/workflow/coverage.json` with summary metrics, per-category item details, raw hits, and issues.
- Coverage policy is synchronized with the workflow contract enums. If a new trigger, step, or supported UI pair is added without updating the coverage policy, the coverage check fails with `WSC901`.

Current coverage target:

- all implemented `WorkflowTriggerType` values are required
- all implemented `WorkflowStepType` values are required
- all supported `step.ui.show_interaction` kind/component pairs are required

## Notes

- These samples are intended as examples and can be imported, copied, and adjusted per user or team needs.
- Validate all sample definitions with `task lint:contracts:workflow`.
- Validate sample-set contract coverage with `task test:workflow:coverage`.
