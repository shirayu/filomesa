# Repository Tools

Repository tools are development-time commands and machine-readable contracts.
They enforce project policy, generate derived artifacts, or produce explicit
maintainer output. Product runtime code must not import from `scripts/`, and
script implementation details must not become product configuration.

## Script Ownership

Long-lived scripts belong to an owner directory selected by the command's
observable behavior:

- lint entrypoints check repository contracts and report violations through the
  process exit code;
- generate entrypoints produce generated artifacts from source-of-truth inputs;
- audit entrypoints produce inventories, migration status, or report output for
  maintainers;
- tools entrypoints provide explicit maintainer CLIs that are not core lint,
  generation, or audit commands;
- packages hold reusable implementation modules imported by public entrypoints;
- shared script libraries hold narrow helper APIs that are not tied to one
  checker or generator.

A check's implementation belongs under `scripts/lint/{py,ts}/<group>/` only
while it stays a single file (or a thin subdirectory whose files are all
imported by one entrypoint in that same subdirectory). Once a check's logic
grows into a multi-file implementation package, that package moves under
`scripts/packages/`, and `scripts/lint/{py,ts}/<group>/` keeps only the thin
`check-`/`check_` entrypoint that imports it. Do not grow a checker
implementation directly under `scripts/lint/{py,ts}/<group>/`.

The repository root of `scripts/` is not an implementation owner. Do not add
root-level compatibility wrappers for moved scripts; update Taskfile, CI, docs,
tests, generated artifacts, and imports to the owning entrypoint instead.

`scripts/lib/repository-files.ts` owns synchronous repository file collection
for checkers. Callers provide explicit roots and may add checker-specific
directory exclusions, filename suffixes, and file predicates. The collector
always excludes standard tool and generated directories (`.git`,
`node_modules`, `dist`, `coverage`, and `build`); it is not a `.gitignore`
implementation and does not invoke Git. Asynchronous scanners with distinct
traversal semantics remain owned by their checker until an asynchronous
collection contract is defined.

## Entrypoint Contracts

Taskfile and CI commands invoke public entrypoints from the lint, generate,
audit, or tools ownership groups. They do not invoke package implementation
modules directly unless a temporary exception names the migration reason and
owner.

Lint entrypoints keep a callable detection surface separate from process exit
handling. TypeScript lint checks expose pure `runCheck()` functions and use the
shared lint runner for CLI behavior; Python checks expose `run_check()` as the
stable callable entrypoint and should move new formatting and exit-code handling
to `main()`. Generators and audit tools keep generated output and report output
separate from lint violations so task failure semantics remain clear.

Public Python lint entrypoints under `scripts/lint/py/<group>/` that expose
`main()` also expose a top-level `run_check()` function and call it from
`main()`. The repo lint gate owns that structure so detection logic remains
callable from tests without driving CLI parsing. `run_check()` returns failure
information instead of terminating the process; the gate flags common direct
spellings of process termination (`raise SystemExit`, `sys.exit(...)`, bare
`exit(...)`/`quit(...)`) written directly in a `run_check()` body as a
best-effort authoring-mistake heuristic. It does not prove the absence of
indirect, aliased, or dynamically dispatched termination, and it is not a
process-ownership or security-boundary guarantee.

Checks that validate generated, derived, or acceptance artifacts must compare
against an independently owned contract, source of truth, or independently
implemented expectation. Recomputing an artifact with the same function or
builder that produced it and comparing the result back to itself is only an
invariant check, not artifact validation. If derivation logic is the intended
source of truth, non-trivial branches in that derivation must be covered by an
independent table, contract input, or test oracle.

Bad: `expect(renderArtifact(input)).toEqual(renderArtifact(input))`.
Good: `expect(renderArtifact(input)).toEqual(FIXED_ARTIFACT_FIXTURE)`.

Use `task -a`, Taskfile variables, generated artifacts, and the owning lint
checks as the current inventory. Docs describe the boundary and the owning
verification, not every current script.

## Documentation Implementation Anchors

Documentation may name concrete repository symbols when a complex concept
needs an implementation map. Such a page opts into drift detection by placing
one `implementation-symbols` HTML comment before its first heading. The
manifest lists every repository-owned implementation symbol referenced by the
page, grouped by the file that declares or publicly re-exports it.

```html
<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

scripts/example/check-example.ts:
  - ExampleContract
  - checkExample
-->
```

Paths are repository-relative; paths and their symbol lists stay sorted. List
concrete types, functions, classes, enums, and constants owned by the
repository. Do not list external-library symbols, diagnostic codes, vocabulary
values, general concepts, or implementation helpers that the page does not
reference. The manifest is exhaustive for the page, not for the source files.

`lint:repo:doc:implementation-symbols` discovers opted-in Markdown files and
checks `.ts`, `.tsx`, and `.py` entries for the named declarations. It detects
stale navigation anchors; it does not make them public APIs or validate their
signatures, relationships, or behavior. Adding an unsupported source language
requires extending the owning check rather than falling back to text search.

HTML comments are machine metadata rather than reader-facing documentation.
The documentation line-count check excludes them, while still counting visible
content on a mixed line and HTML-comment examples inside fenced code blocks.

## Config Ownership

`config/` owns machine-readable repository contracts used by development
tooling. Human-edited contract inputs and generated artifacts both live there
when the contract is consumed across scripts, tasks, docs checks, or generated
frontend artifacts.

Configuration is grouped by owner responsibility: lint-facing contracts,
repository-wide policy inputs, backend architecture checker configuration,
test-lint behavior, and generated schemas. The groups are stable ownership
boundaries, not a manually maintained file inventory.

Semantic identifier policy and scripts-internal semantic contracts have
separate owners. `config/policy/semantic-types.json` configures application
backend/frontend identifier policy and its runtime representations
(`uuid`, `string`, `integer`). It does not own scripts' internal lint model
contracts, such as checker input/output shapes or generated artifact field
types. Those scripts contract-critical fields are owned by their Python source
models and guarded by the scripts semantic contract lint; extending the runtime
semantic policy is not a substitute for typing those internal contracts.

The `SemanticTypesPolicy` Pydantic models own the semantic policy schema and
custom invariants. The generated
`config/schema/semantic-types-policy.gen.json` artifact publishes that schema
and invariant contract to the TypeScript checker. Its companion
`config/schema/semantic-types-policy.gen.sha256` artifact binds the checked
contract payload to the generated content. The Python contract check keeps both
artifacts synchronized, while the TypeScript guard verifies the digest and then
validates policy input independently before frontend scanners consume it.
Missing, malformed, or drifted policy input fails closed at the scanner boundary.

Application semantic-type scanners and scripts-internal contract guards use
different detection strategies. Application scanners cover broad production
code and may use policy-driven candidate detection to find likely boundary
issues. Scripts-internal contract guards protect fixed source-of-truth models,
so they should fail closed on a small set of allowed annotation shapes instead
of accepting any annotation that merely contains a semantic-looking type name.
For guarded scripts-internal models, every target field must be classified as a
semantic expectation or as a primitive allowance with a reason. Unclassified
fields are contract coverage drift and should fail before later implementation
stages consume the affected artifact.

Generated config artifacts use `.gen.json` and must be refreshed through the
owning generation task before committing dependent changes. Generated schemas
belong under `config/schema/`; other generated artifacts live with the
contract owner unless the owning tool documents a narrower output path.

Generated artifact freshness checks and generated public-shape checks are
separate contracts. A freshness check may compare an artifact with the current
renderer output, but it does not prove that the renderer still emits the
intended public types. When generated TypeScript artifacts expose
contract-critical fields, a separate lint guard should inspect the generated
public shape directly and fail if branded identifiers or closed vocabularies
regress to plain primitives.

Do not add compatibility aliases for old config paths. Moving a contract means
updating Taskfile, CI, docs, tests, consuming scripts, and generated artifacts
to the owning path in the same change.

## Lint Metadata

Lint guide metadata is a human-facing source contract for custom lint checks.
It points at checker sources, task wiring, category ownership, and the docs that
explain the rationale. Generated guide artifacts belong under `config/` and are
verified by the lint-guide checks.

[Custom Lint Scripts](lint-custom-scripts.md) owns the detailed guide workflow;
[Lint Strategy](lint-strategy/README.md) owns lint group semantics. This page owns the
broader repository-tool boundary.
