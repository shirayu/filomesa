# Workflow UI Interactions

Workflow UI interactions let workflow definitions render small, session-scoped
controls in chat and handle user actions through workflow events.

## Purpose

The UI interaction contract exists so automation can expose choices or notices
without hardcoding those controls into chat components. The workflow owns the
interaction definition; chat owns rendering placement, focus, session scope, and
user experience.

## Contract

- interaction state is scoped to the active chat session;
- switching sessions clears prior session interaction state before session-open
  workflows render new state;
- action events are routed to the workflow that rendered the interaction;
- returned interaction state replaces the owner's previous interaction state;
- unknown payload keys and unsupported component/action combinations are
  rejected by validation.

## Supported Shape

The generated workflow contract owns the exact component and interaction-kind
vocabulary. Docs should not duplicate the full schema. The stable model is:

- display-only interactions surface workflow state to the user;
- action/confirmation/selection/input interactions emit
  `workflow_ui_action` events;
- action payloads carry explicit data needed by the click handler;
- `set_compose_input` may prefill the composer, but the user remains in control
  of sending.

## Runtime Boundaries

Interaction UI must not block normal chat controls longer than the workflow run
requires. Existing buttons remain operable until a workflow run replaces the
interaction state.

Workflow UI is not a general component plug-in system. New components require a
backend contract change, generated frontend update, validation coverage, and UI
tests.
