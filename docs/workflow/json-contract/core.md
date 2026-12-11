# Core Models

Workflow JSON is a persisted user-authored contract. Field names and meanings
are compatibility-sensitive even when the frontend editor changes.

## WorkflowDefinition

A workflow definition owns identity, display metadata, enabled state, execution
priority, events, and default error policy. `events[]` is the normal structure;
single-event legacy shapes should not be preserved without an explicit migration
decision.

The numeric defaults below are machine-checked against the generated workflow
contract:

| field | owner | meaning | default |
| --- | --- | --- | --- |
| `schema_version` | backend workflow model | accepted workflow schema version | `4` |
| `execution_priority` | backend workflow model | default ordering priority within one trigger | `100` |

Workflow schema version 4 may declare optional `inputs`. Each input has a
required default; supported controls are `select`, `text`, `textarea`, `rows`,
and `boolean`. Boolean defaults and overrides remain JSON booleans. A `rows`
input declares one or more named string columns and defaults to an empty list.
Its value is a list of objects keyed by those column names. Empty rows are
discarded, empty cells are omitted, and a partially filled row is rejected when
any required column is empty. Templates and `when` conditions may reference
declared values through `inputs.<name>`; a whole-expression template reference
preserves the structured list value. A workflow without `inputs` continues to
run with an empty input namespace.

Optional `composer_visibility.model_id_contains` lists case-insensitive literal
substrings used to filter composer discovery against the selected model ID. Any
listed alias may match. A conditioned workflow is hidden until a model is
selected. This metadata does not enable a workflow or affect execution
eligibility. Chat events with model-specific side effects must gate those
effects in each event's `when` condition using the model of the conversation.
For `trigger.chat.before_stream_start`, `event.chat.conversation_model` is the
selected chat model, while `event.chat.selected_model` is the model used to
generate the title or chat response. They are normally equal for chat requests,
but can differ when a dedicated title model is configured. The conversation
model is always present, including automatic title preflight; `selected_model`
may be null only during automatic title preflight when no title model is
configured. Use `conversation_model` to guard model-specific title workflow
effects. For other chat triggers, `selected_model` remains the conversation
model. Composer visibility is not a runtime guard. Workflow exports serialize the
normalized definition contract and change only the JSON ID representation.

Preset catalog files carry a stable `preset_id`, a version label in the
`vYYYY-MM-DD HH:mm JST` format, and an `update_note` alongside the workflow
definition. Import copies portable `preset_origin` attribution into the user
workflow, containing the source ID, installed version, and canonical source
fingerprint. The fingerprint excludes the workflow instance ID, enabled state,
and prior provenance. Catalog notes are descriptive metadata; runtime execution
does not consume them. Older v4 workflow records may omit `preset_origin`.

Preset updates target both the stable preset ID and one installed workflow ID.
They keep the installation ID and its enabled state while replacing the source
definition and provenance together. An installation whose content fingerprint
differs from its recorded source requires explicit confirmation using its
current fingerprint and revision. Workflow responses carry a non-null
`updated_at` revision; edit, enabled-state, preset-update, and delete writes
must include the revision they read. A stale write returns a conflict and has
no persisted effect.

## WorkflowEventDefinition

An event binds a trigger to a `when` condition, ordered steps, and optional
error-policy override. Event IDs are unique within a workflow and appear in
diagnostics/history, so renaming them is compatibility-impacting for existing
definitions and tests.

## StepDefinition

A step has an ID, type, params, and optional fallback/error behavior as defined
by the generated contract. Step IDs are unique across workflow events so runtime
results and execution history are unambiguous.

## ID Representation Boundary

Backend uses typed workflow IDs at boundaries. Frontend and JSON represent them
as strings generated from the backend contract. Do not treat workflow IDs as
arbitrary UI-only strings.

The persisted contract and runtime state use UUID workflow IDs. Mini62ID values
with the `wf_` prefix are a frontend representation boundary for display, URL
query values, and JSON export. Backend APIs must continue to accept and return
UUIDs only; they should not encode, decode, or store Mini62ID values.

Frontend import may accept either UUID or Mini62ID input, but it normalizes to
UUID before saving or executing a workflow. Changing this boundary affects
shareable URLs, exported workflow JSON, and existing user-authored definitions,
so it requires an explicit compatibility decision.
