# Triggers

Triggers describe when workflow events run and what read-only `event` payload is
available to `when` and steps.

## Vocabulary

The generated workflow constants own the exhaustive trigger list. Current
trigger families are chat-scoped: before stream start, user message submitted,
stream chunk received, stream finished, session opened, and workflow UI action.

Adding a trigger is a contract change. It requires backend model updates,
generated frontend constants/types, editor metadata, validation tests, runtime
tests, and sample coverage where policy requires it.

## Payload Policy

Trigger payloads should expose stable application facts, not frontend component
internals. Payloads are read-only during workflow execution. Steps that need to
change state must do so through their own step contracts and allowed patches.

Chat payloads may include session identity, selected model, chat parameters,
prompt config, request messages, stream status/content, interaction metadata,
and safe telemetry depending on trigger kind. Use generated types for exact
fields.

## Stream Trigger Semantics

Stream chunk triggers may fire frequently and are coalesced by execution
semantics. Payloads should be safe to process repeatedly and should not require
every intermediate chunk to be observed.

`stream_finished` is the terminal trigger for success, abort, or error and is
the right place for final-message and telemetry-dependent automation.

## UI Action Semantics

`workflow_ui_action` payloads are scoped to the interaction owner workflow.
Action payload data must be explicit in the rendered interaction definition; do
not depend on hidden state from the prior display run.

## Editor Metadata

Editor field metadata is generated from the same backend source of truth as the
contract. Do not hand-maintain parallel trigger payload path lists in frontend
code.
