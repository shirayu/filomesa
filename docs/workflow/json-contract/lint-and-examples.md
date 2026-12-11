# Lint And Examples

Workflow lint and examples protect the contract between user-authored JSON,
runtime behavior, and editor support.

## Lint Contract

Workflow lint checks static properties that should fail before runtime: schema
shape, naming, vocabulary, JsonLogic safety, file-safety rules, and sample
coverage policy. Catalog presets under `examples/workflow/` must set their
top-level `enabled` field to `true`, so importing a preset activates the
behavior the user selected. Runtime tests cover dynamic behavior such as
ordering, guards, coalescing, patches, and UI action handling. The sample
coverage policy is enforced by
`scripts/lint/py/contracts/check_workflow_sample_coverage.py`. Its policy is
owned by `scripts/lint/py/contracts/check_workflow_sample_coverage_policy.py`;
unit tests exercise that policy using workflows from `examples/workflow/`.

## Examples

Examples should be minimal, importable workflows that demonstrate stable
contract behavior. Avoid examples that only restate generated schema syntax.

When adding vocabulary, include examples only where they clarify behavior or are
required by sample coverage policy.
