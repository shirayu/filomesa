# Task Split Contracts

Task split contracts protect large, contract-driven implementations from losing
work when one plan is divided among several owning tasks. They are appropriate
when a split has at least three child tasks, crosses several system boundaries,
controls a high-risk migration or durable-state change, or reserves a separate
integration task. A split must also have an independently owned source
inventory; without one, the check cannot prove that the plan is complete.

Small refactors and single-owner changes should not create these artifacts.
This mechanism validates execution ownership and evidence coverage. It is not a
project tracker, scheduler, or substitute for the product contract.

## Responsibility Boundaries

The Pydantic models in `scripts/packages/task_split_contract/models.py` own the
active manifest and registry shapes. The checked-in minimal draft under
`config/task-splits/templates/` shows how the active models fit together without
copying a production plan. The models, rather than this document, are the source
of truth for artifact fields. Project closure inventories are owned by the
project owner and are used only to remove project-scoped execution artifacts.

The reusable package owns structural invariants:

- unique split, task, item, criterion, and source-assignment identities;
- a known, acyclic task dependency graph;
- exactly one non-integration implementation owner per contract item;
- implementation, test, and completion evidence for each item;
- exact coverage of independently loaded source inventories;
- active manifest lifecycle and registry membership.

Each split supplies an adapter that owns its semantic expectations: allowed
tasks and dependencies, required contract items and owners, integration
criteria, source inventory identity, and any task-specific criterion naming
policy. The generic package
must not import an adapter's task IDs, row IDs, integration owner, or gate
commands.

Criterion IDs form one repository-check namespace across item part files and
manifest-level integration criteria. Their uniqueness is not scoped to the
artifact or syntax location where a criterion is declared.

The product contract and promotion evidence remain separate from both layers.
An adapter may read those artifacts to present their actual identity to the
generic check, but its expected inventory and ownership must come from an
independent source.

## Independent Expectations

An active manifest without a registered adapter fails closed. Do not generate
the adapter from the manifest, derive expected rows from the implementation
being checked, or use a manifest digest as the only inventory oracle. Such
checks only prove that an artifact agrees with itself.

The adapter fixes independently reviewed expectations, while the manifest
records the execution assignment. The owning check compares both directions
and separately validates full semantic digests, source item coverage, and
assignment targets. Mutation tests must alter one of these properties and
assert the independently expected failure reason.

An adapter may also own supplemental inventories when a split has a boundary
that cannot be represented by a source-row assignment alone, such as public
contract handoffs or parallel implementation ownership. Those inventories must
remain checked-in, closed, and independent from the manifest; their checker
must reject missing, unknown, duplicate, unowned, or overlapping entries.
When a shared symbol, type, migration, or contract row prevents parallel work,
the adapter must require a serial dependency rather than treating separate
edits in one file as evidence of independence.

Supplemental inventories that define task completion proof must also state how
each row is consumed. Field inventories, closed vocabularies, persisted
round-trip expectations, retry identity matrices, and non-effect surfaces are
different proof dimensions; coverage of one dimension does not imply coverage
of another. The owning adapter or focused check should fail when an inventory
row has no matching proof case, when a proof case is not backed by an inventory
row, or when a representative case is used as the only evidence for an
exhaustive criterion.

When a parent task is replaced by child tasks, the child split must reassign
every active manifest item owner, criterion owner, source assignment
verification owner, and task dependency away from the replaced parent in the
same change that registers the children. The generic checker compares the
manifest only against the adapter's own expectations, so the adapter's
independently reviewed expectation must change in the same commit; review the
reassignment against that expectation, not only `lint:repo:task-split-contracts`
greenness.

Large splits may use an integration-only handoff artifact while the split is
active. It must bind every handed-off item to its independent source item,
owner, proof path, and mutation identity, and must reject missing, unknown,
duplicate, wrong-owner, stale-identity, or wrong-criterion evidence. Downstream
tasks may depend on such a handoff only for the fields it explicitly names.

Use a separate, independently reviewed expectation for the proof row whenever
the checked behavior can otherwise agree with itself. For example, a persisted
round-trip proof should compare the retrieved value with a literal expected
record or fixture, not with the same mapper output that wrote it. A retry
mutation proof should enumerate the owned fields to mutate from the contract
inventory, not from the implementation branch currently under test. A
non-effect proof should name each owned side-effect surface and verify it
directly; asserting that the command raised is not enough.

## Project-scoped lifecycle

Task-split metadata is an execution artifact owned by the project that created
it. The project owner explicitly accepts closure; task status never infers
closure. While a project is active, its archive and project-specific metadata
remain available regardless of whether an individual task is completed, frozen,
or deferred.

The project owner maintains an independent inventory for this boundary. It
names the project archive roots, project-specific split metadata, registry and
legacy identity entries, archive-only checkers and receipts, and the live
production/test inputs that must remain. The inventory is a contract for
cleanup ownership, not a second source of product behavior.

Project closure deletes every item in the project inventory. Archive-only
evidence, receipts, handoffs, tombstones, and task history are not moved to a
new directory or promoted into a permanent registry. Shared production code,
behavior tests, resource harnesses, and their direct input fixtures remain at
their existing owners. The post-closure check must show zero references to the
deleted archive and any legacy archive alias, while confirming that
the listed live consumers still exist.

Reopening work starts a new project with new split identities. The policy does
not add a machine-checked denylist for reusing an old identity; deleted archive
history is not a lifecycle source of truth.

## Adding A Split

Start from the minimal draft, create an independent expectation adapter, and
register the manifest only while its project is active. Keep contract
items and source assignments in focused part files when the plan is large.
Run `task lint:repo:task-split-contracts` and the generic mutation tests before
depending tasks begin.

The owning gate is `lint:repo:task-split-contracts`. Its public entrypoint is a
thin repository adapter; reusable detection remains under
`scripts/packages/task_split_contract/`.

Both the registry check and the explicit single-manifest check return artifact
load and validation failures as issues. This failure shape covers the
registry, active manifest parts, and adapter-owned source inventories;
malformed external input must not escape through the detection API as an
exception. Both checks are limited to active current-state validation.
