# Lint Strategy

`task lint` is a collection of independently runnable groups. Each group owns
one class of contract, so a failure identifies the kind of problem and a
change can run the relevant checks without treating lint as one undifferentiated
pass. `task` still composes every group for CI and pre-merge confidence.

## Why Grouped, Not Flat

A flat list makes every check either always-run (slow and noisy for unrelated
changes) or manually selected per change (error-prone). Contract groups make
the selection legible: a frontend UX change can run `lint:ux`; a backend
contract change can run `lint:contracts` and `lint:architecture:backend`.
Group names describe the protected contract, not the implementation tool, so
the grouping remains stable when a checker changes.

Discover the current task inventory with `task -a | grep lint:`. It is the
source of truth for existing tasks; this documentation defines their stable
responsibilities.

## lint:style

Owns the common development baseline: formatting, static types, imports, and
language-level rules, not product behavior.

## lint:architecture

Owns Clean Architecture direction, Unit of Work access, repository
registration, and feature-boundary checks. A failure normally means a layer is
reaching across a boundary it does not own.

It also rejects production frontend imports of test-only modules, including
generated frontend sources. Test support belongs behind the test boundary and
must not become a production dependency.

The policy-defaults check covers numeric defaults across backend use cases,
presentation, and infrastructure. Domain constants and infrastructure config
own shared defaults; scoped exemptions require a reason in the source comment.

Regex usage is checked here as a candidate policy, not as a blanket language
ban. `lint:architecture:regex-usage:backend` and
`lint:architecture:regex-usage:frontend` compare AST candidates with the
reviewed `config/policy/regex-usage.json` baseline. Unregistered candidates and
baseline drift are errors. See
[Regex Usage Policy](../regex-usage.md).

## lint:contracts

Owns generated/API/workflow/error-code contract drift and generated artifact
consumption. It also protects contract-critical script fields from widening to
plain primitive annotations.

It owns closed-contract widening (CCW), which detects supported frontend
boundaries where a generated brand or closed string type widens to a primitive.
`lint:contracts:closed-contract-widening` validates the policy and generated
acceptance artifacts; `lint:contracts:semantic-types:frontend` scans production
usage for `CCW000` and `CCW001`. Neither succeeds on behalf of the other. See
[Closed-Contract Widening](../closed-contract-widening/README.md) for scope and
the fail-closed rationale.

## lint:providers

Owns LLM provider adapters, streaming error structure, timeout guards, and
provider contract coverage.

## lint:hardcode

Owns duplicated source-of-truth values and raw constants at API, workflow,
storage, auth, and UI/runtime boundaries.

## lint:ux

Owns frontend lifecycle, query, modal, layout, and user-facing guardrails.

## lint:repo

Owns repository hygiene: documentation, task metadata, URL domains, package
manager policy, and public Python lint-entrypoint structure. The entrypoint
check keeps CLI behavior separate from pure `run_check()` detection; its direct
process-termination detection is a best-effort heuristic, not a proof of
process ownership.

It also validates active task-split manifests against independent expectations.
Project closure removes accepted or retired history artifacts instead of
preserving them through frozen receipts. See
[Task Split Contracts](../task-split-contracts.md).

Cast safety is enforced by the language-specific
`lint:repo:cast-policy:python` and `lint:repo:cast-policy:typescript` tasks.
They own the closed category, owner, and `allowed`/`forbidden` disposition
vocabulary for live cast sites. Live checkers use the cast policy rather than
Task Split inventory evidence. The TypeScript checker also rejects every
unregistered `as unknown as` assertion; generated semantic constructors and the registered
compiler API helper are matched by exact source identity and symbol.

The separate `lint:repo:typescript-never-casts` check is a zero-tolerance rule for
TypeScript assertions to `never`, including both `as never` and
`<never>value`. It rejects all such assertions without a baseline exemption.

`lint:repo:regex-usage:non-production` reports unmarked regex candidates in
scripts and tests with error severity. The Task uses `ignore_error: true`, so
the diagnostics are non-blocking and do not fail the task or aggregate build.
It is intentionally separate from the production architecture checks and from
the bounded TypeScript repo aggregate.

## lint:deadcode

Owns unused Python and TypeScript code and unowned compatibility surfaces.
Prefer deletion to suppression. The TypeScript check uses Knip with explicit
entry points to detect unused files and exports, and ignores generated/test-only
surfaces, including the generated workflow barrel. The existing TypeScript
compiler checks unused locals and parameters.

Python dead-code checks run vulture twice. The first run blocks unused imports
and unreachable code at high confidence across production and test code. The
second run blocks unreferenced functions, classes, methods, properties, and
attributes in production and script code, counting references from tests as
usage.

The second run deliberately ignores unused variables: enum members and Pydantic
fields are consumed by reflection and generated contracts, which a name-based
tool cannot trace. Their liveness is owned by the generated contract checks.
It also ignores findings inside `tests/` because pytest discovers fixtures and
hooks by name. Reviewed false positives and test-only surfaces are recorded
with a reason in `tests/vulture_whitelist.py`; prefer deleting dead code over
adding entries. Definitions referenced only by tests are not reported.

## lint:dependencies

Owns the boundary between Python source imports and declared project
dependencies. The language-specific checks use deptry for Python and Knip for
TypeScript to reject imports that are only available through transitive
dependencies or are otherwise missing from the owning dependency declaration.

## lint:compat-exports

Owns accidental public compatibility aliases and export-surface drift.

## lint:tests

Owns structural classes of meaningless or near-meaningless tests. See
[Test-Quality Gates](test-quality.md) for inventories, promotion policy,
exemptions, and scenario coverage.

## lint:landing

Owns type checking for the `landing/` static site (Astro + Tailwind CSS).
Style and formatting for its TS/JS/CSS files are covered by `lint:style:biome`
like the rest of the repository; `.astro` files are checked by `astro check`
since Biome does not support that extension.

## Further Reading

- [Custom Lint Scripts](../lint-custom-scripts.md): adding, naming, and
  documenting a project-specific check.
- [Checker Design](checker-design.md): when custom static analysis is justified
  and how to keep its test cost bounded.
