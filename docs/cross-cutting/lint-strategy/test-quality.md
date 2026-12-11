# Test-Quality Gates

`lint:tests` detects structural test failures that can leave a suite passing
without providing useful evidence: trivial or missing assertions, E2E
soft-locator fall-through, and real-time dependence. Rule implementations live
in `scripts/packages/test_quality/`;
thin public entrypoints follow the [Custom Lint Scripts](../lint-custom-scripts.md)
convention.

## Behavioral Evidence

Tests should establish contract behavior and outcomes, not implementation
structure. Expected values should come from an independent source, such as a
literal, fixture, persisted result, or user-visible state. Do not treat a mock's
return value echoed by the system under test, or a second execution of the same
non-trivial logic, as independent evidence.

Implementation boundaries may themselves be contractual, including adapter
mapping, persistence, and locking. Test those boundaries through observable
inputs and results; avoid coupling assertions to private attributes or
incidental call order. Test names should describe only what the test actually
observes.

Negative tests should identify the expected failure category or code and check
that forbidden side effects did not occur where that is part of the contract.
Time-dependent behavior should use controlled clocks, events, or barriers rather
than wall-clock waits. A wall-clock exception should state its reason and scope.

## Exemptions

Reasoned exemptions use `lint: <directive> - <reason>`. Python recognizes only
`tokenize` comment tokens and TypeScript only scanner single-line trivia;
strings, URLs, templates, and block comments never suppress a finding. The
shared fixture in `config/lint/comment-exemption-fixtures.json` is the grammar
oracle. Individual rules own directive names and placement; the adapter owns
recognition and a non-empty reason.

## Promotion And Inventories

Rules begin in warn mode with Taskfile `ignore_error: true` while reviewed
instances are resolved, then promote independently to error mode. A green
warning-mode task does not establish that the class is absent.

`lint:tests:assertion-inventory`,
`lint:tests:assertion-inventory:ts`, and `lint:tests:time-inventory` compare
findings bidirectionally with their reviewed disposition inventories. Each row
records category, disposition, owner, proof, and promotion eligibility. Missing
rows, reappeared closed rows, and vanished assigned findings fail the gate.
Assertion-quality and time-dependence rules have closed their inventories and
are blocking.
The E2E soft-locator and reviewed call-index checks are also blocking; they own
their policies directly without acceptance-file-specific bridge rules.

Test-safety checks that inspect test or E2E source belong to this `tests` owner,
including temporary-directory, stable-time, external-I/O, database-isolation,
async-boundary, SSE, stream-read, and top-level spy checks. A bounded TypeScript
batch is an internal implementation detail; each individual check task is the
public interface for focused runs and task documentation.

## Chat Scenario Coverage

`lint:tests:chat-scenario-coverage` validates scenario-manifest existence,
closed proof-layer vocabulary, E2E policy, and referenced evidence. It does not
prove assertion semantics; the owning test files must provide the visible or
contract-visible oracle.
