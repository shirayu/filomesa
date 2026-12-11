# Cross-Cutting / Development

This page records repository-wide development policy. Detailed implementation
patterns belong in the owning architecture documents.

## Change Policy

Prefer clean source-of-truth changes over compatibility aliases. If a change
breaks API, generated frontend types, persisted data, workflow definitions, or
operator behavior, call that out before implementing and update the affected
contracts in the same change.

Do not preserve deprecated fields, aliases, or duplicate schemas merely to avoid
frontend edits. Regenerate contracts and let type/lint failures guide the
refactor.

Prefer designs where the source of truth lives in code (types, schemas,
generated artifacts) and is enforced by writing normal code, not designs that
depend on a lint rule, a test, or a documentation note to remember a rule that
code could enforce directly. Add lint/tests as a backstop for what code
structure cannot yet guarantee, not as the primary mechanism.

## Documentation Policy

Docs should explain intent, responsibility, contracts, design rationale, stable
behavior, and compatibility risks. Remove details that are obvious from code or
better verified by generated artifacts and lint.

When adding documentation, prefer updating an existing owner document. Create a
new document when it has a distinct reader, purpose, contract, or stable
ownership boundary, or when keeping the material in an existing document would
make that document harder to use. A line-count warning is a review signal, not
by itself a reason to create a document or remove stable contract content. If a
page reaches the hard limit, split it only along a meaningful responsibility or
reader boundary; do not fragment a coherent contract solely to satisfy a
threshold.

The documentation line-count policy is owned by
`config/lint/line-counts.json` and enforced by
`task lint:style:line-count:docs`. The warning and hard-error thresholds are
intentionally separate so normal growth can be reviewed before a structural
split is required.

The same policy applies to Taskfiles: their threshold is owned by
`config/lint/line-counts.json` and enforced by
`task lint:style:line-count:taskfiles`. A Taskfile that outgrows it is split
into `flatten: true` includes so task names stay unchanged.

## Hardcoded Values

Hardcoded values are acceptable only when they are local implementation details
with no cross-boundary meaning. Values that affect API contracts, workflow
vocabulary, storage keys, auth behavior, semantic IDs, or user-visible policy
must live in the owning contract/source of truth.

## Semantic Types

See [Semantic Types](semantic-types.md) for the policy on policy-covered
identifiers and byte-size-like values crossing boundaries.

## Backend Standards

| area | standard |
| --- | --- |
| Dependency direction | Preserve Clean Architecture boundaries. |
| Repository access | Access repositories through `UnitOfWorkInterface`. |
| I/O boundaries | Use Pydantic models. |
| Expected failures | Use `AppException` and canonical error codes. |
| Infrastructure concerns | Keep provider, storage, database, and framework concerns in infrastructure or presentation. |
| Console output | Use rich console helpers instead of direct `print`. |

## Frontend Standards

| area | standard |
| --- | --- |
| Contracts | Consume generated API/workflow runtime constants and their derived closed types instead of duplicating value sets or importing closed types from schema modules. |
| Browser persistence | Use shared storage APIs and `STORAGE_KEYS`. |
| App-global side effects | Keep them in owned lifecycle components. |
| Hidden query hooks | Gate them behind open/mounted state or document an exemption. |
| User-facing text | Keep UI strings in locale resources. Error-code messages live in `error.json` and are kept in sync with the backend codes by `lint:contracts:error-codes` (see [Error Handling](../backend/architecture/error_handling.md#verification)). |

## Review Focus

General review and bug-fix policy is owned by [AGENTS.md](../../AGENTS.md).
This page retains the repository-specific boundary and contract review
checklist below.

For frontend semantic-type changes, inspect propagation from parsing to the
final consumer; check for a missing `parseXxx`/`trustedXxx` call or a branded
value passed through an intermediate primitive parameter or prop. Allow
primitive destinations only at explicit presentation or untyped integration
boundaries with a documented reason; otherwise preserve the brand.

For staged handoffs, verify scenario coverage, required-field assertion
coverage, payload identity or provenance preservation, and mutation sensitivity
as separate properties. The owning acceptance check must compare the
authoritative stage input with the actual output and reject an equivalent-looking
payload from another owner, syntax tree, or source. Proof shapes for `all`,
`each`, or `round-trip` criteria are owned by
[Contract Proof Review](contract-proof.md).

When a contract-driven plan is split across at least three child tasks, crosses
several system boundaries, protects a high-risk migration or durable-state
change, or delegates final integration to a separate owner, assess it against
the [Task Split Contracts](task-split-contracts.md) adoption criteria.

## Boundary Review Checklist

When a change crosses layers, answer these questions before fixing the visible
symptom:

- Which layer owns the value or decision at this boundary?
- Is the contract enforced by a semantic type, generated artifact, shared
  helper, lint rule, or focused builder?
- Could a rich object copy carry stale IDs, owner fields, response-only data,
  telemetry, or UI-only state into a new context?
- Does the test cover the boundary value that failed, not only the nearby
  transformation?

Use comments to explain local intent, not as the only guardrail for boundary
values. Raw IDs, byte sizes, storage keys, generated value sets, search-index
text, settings apply state, and provider/save payloads should have an owning
contract that makes misuse visible.

For vertical contract changes such as auth, settings, persistence, or generated
API schemas, review the full contract surface in one pass:

- domain entity fields and infrastructure model columns must agree on type,
  nullability, defaults, and ownership of initial values;
- repository methods that implement the same operation should share the same
  target-row predicates and state-transition semantics;
- settings renames must update the source-of-truth model, runtime composition,
  persistence compatibility plan, environment templates, CI/runtime wiring, and exposed
  admin/API/CLI schemas together or explicitly defer named call sites;
- database shape changes must update the current SQLModel baseline and current
  provisioning artifacts. Retained-database upgrades follow the reviewed
  revision contract owned by [Database Baseline](../backend/architecture/database_baseline.md#retained-database-upgrade);
- lifecycle tests should cover boundary values, including exact expiry time,
  already-revoked rows, migrated legacy config, and generated contract drift.

Keep `domain-spread-allow` exemptions narrow and reasoned. If a spread changes
the meaning or lifecycle of a domain-shaped frontend object, replace it with the
owning builder or mapper.

## Bug Fix Policy

Follow the bug-fix policy in [AGENTS.md](../../AGENTS.md), using the
[Boundary Review Checklist](#boundary-review-checklist) for cross-layer changes.

## Quality Gates

Use `task` as the full repository gate after changes. Use targeted tasks when
the change is scoped, and run generation before fixing frontend contract errors
after backend contract changes.
For frontend lifecycle or service ownership changes, include
`lint:architecture:ts-custom` or the specific owning custom lint task in the
targeted gate so Provider/Manager/PageEffects/Facade ownership checks run.
