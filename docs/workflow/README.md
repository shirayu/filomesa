# Workflow Documentation Index

Workflow is the declarative automation layer for chat behavior. These docs
describe the stable contract: model intent, execution semantics, UI boundaries,
validation ownership, and generated JSON contract policy.

## Reading Order

1. [Concepts and Model](./concepts-and-model.md)
2. [Execution and State](./execution-and-state.md)
3. [JSON Contract](./json-contract/README.md)
4. [Workflow UI Interactions](./ui-interactions.md)
5. [Validation and Operations](./validation-and-operations.md)

## Status Language

- `implemented`: accepted by validation and available in the runtime.
- `defined but disabled`: reserved in contract/editor policy but unavailable in
  standard authoring.
- `planned`: non-normative future design; not part of the current contract.

## Documentation Rule

Generated workflow types and constants own exhaustive vocabulary. Docs should
explain why the vocabulary exists, how it behaves, and which compatibility rules
must hold.
