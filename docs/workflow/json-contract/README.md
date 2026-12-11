# Workflow JSON Contract

Backend Pydantic workflow models are the source of truth for the workflow
envelope; per-step params are owned by the frontend runtime, as described in
[Step Parameters](./step-params.md#ownership). This section explains the meaning
and compatibility expectations of the generated JSON contract.

## Sections

- [Core Models](./core.md)
- [Triggers](./triggers.md)
- [Steps](./steps.md)
- [Step Parameters](./step-params.md)
- [Execution History](./execution-history.md)
- [Lint and Examples](./lint-and-examples.md)

Use generated TypeScript types/constants for exhaustive field and vocabulary
inventories.
