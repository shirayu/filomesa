# Step Parameters

This document records semantic expectations for step params. Generated types do
not describe them: backend workflow models and the generated contract define
`params` only as a JSON object.

## Ownership

The frontend workflow runtime owns the per-step params shape and its validation.
Save and import validation lives in
`frontend/src/features/chat/automation/usecases.validation.step.ts` and
`usecases.validation.interaction.ts` next to it; each step executor in the same
directory reads and checks its own params at run time.

The backend validates step-specific params only where `StepDefinition` in
`filomesa/domain/value_objects/workflow_definition_models.py` declares a
validator, plus workflow input references in template params. Backend save
therefore accepts params that the frontend can still reject when the workflow
is edited, imported, or run.

## Mutation Steps

Parameter/chat-prompt/request-context steps may change only request-time state
allowed by the workflow contract. They must not mutate persisted backend state
directly.

`step.set.provider_options` carries declared `chat_template_kwargs` values in
the current provider request patch without interpreting or transforming them.
Workflow params use the generic JSON object contract; the provider request
boundary validates the closed option value shape and omits empty values. The
upstream chat template owns option-specific meaning and accepted values.

Request-message append steps should preserve role and content-part contracts and
must not create provider-specific payloads in workflow JSON.

System-level instruction changes should use the dedicated system-setting step.
Appending a request message with `role: "system"` is rejected because system
messages must be positioned at the beginning of the provider message list.

Request-context replacement and request-message append are separate semantics:
replacement steps replace the request message list they target, while append
steps add authored messages through the step contract.

## Variable And Template Steps

Variable assignment and template-based params resolve against the runtime
context. Missing or invalid references fail according to validation/runtime
policy rather than silently producing misleading text.

Template expressions may read `event`, `vars`, `step_result`, and declared
workflow input values under `inputs.<name>`. Input names are validated when the
workflow is saved, so an undeclared input reference cannot reach execution.

## Control And Guard Steps

Pause/resume/stop and guard steps are safety controls. Max-run and cooldown-like
guards must be deterministic, scoped, and test-covered so workflows cannot create
unbounded loops or surprising generation control.

Resume control must mark the same `workflow_id + run_id` as resume-blocked after
success so the workflow does not immediately re-enter the same run. Workflows
that pause or resume generation should carry an explicit max-run guard.

## LLM Task Steps

LLM task steps are sub-requests governed by the same provider/model/error
contracts as chat generation. They must not bypass provider configuration,
timeouts, or error normalization.

LLM task steps should be guarded by `step.guard.max_runs` or
`step.guard.cooldown`, especially under stream triggers, so a buffered stream
re-evaluation cannot invoke unbounded helper calls. Failed retry attempts still
count against the runtime LLM call budget, and failure diagnostics must not log
prompt text or user input verbatim.

## Transform And Extract Steps

Transform/extract steps operate on validated runtime values. They should return
structured results and explicit failures instead of smuggling parse errors into
free-form strings.

## UI Steps

UI interaction params define session-scoped chat controls and action payloads.
Payloads must contain the data needed by later UI-action handlers; hidden
workflow state is not a reliable handoff mechanism.

When an action handler returns replacement interactions, they replace the
owner's previous interaction state. If it returns none, `clear_on_action`
controls only the current frontend interaction-bar state; it is not persisted
across session switches, reloads, or devices.

Compose-input steps may prefill user text but must leave final send control with
the user.

## Notification Steps

User notifications should be safe, localized where appropriate, and free of
secrets/provider internals. `step.notify.user` emits a toast notification to
the user through `NotificationProvider`; the resolved message is not stored in
workflow execution history — only the fact that the step ran is a durable
record. The frontend UI notification history is a separate, session-local
contract owned by `NotificationProvider` (see
[Notifications](../../frontend/architecture/notifications.md)) and does not
change this execution-history rule. A user setting can suppress
workflow notifications at the notification-domain boundary; that setting
changes UI emission only, not workflow execution or persisted history.
