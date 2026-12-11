# Regex Usage Policy

This policy distinguishes regex syntax from regex necessity. The repository does
not prohibit regex as a language feature. It requires production callers to
register every recognized regex candidate and to state whether a simpler
operation, a parser, or a type validator should replace it.

## Candidate boundary

The checks use language ASTs and a closed syntax set. They do not infer intent
from arbitrary strings, comments, or data flow.

- Python recognizes imports from `re`, calls through an imported `re` module or
  imported `re` member, and `Field(pattern=...)` schema declarations.
- TypeScript recognizes regex literals, `new RegExp(...)`, and `.regex(...)`
  schema calls.
- Production Python is scanned under `filomesa`; production TypeScript is
  scanned under `frontend/src` after excluding test files and test directories.
- Scripts and tests are scanned separately as non-production code; unmarked
  candidates are reported with error severity.

The policy file stores one row per source file and candidate set. Its
`candidate_counts` are an independently reviewed baseline. A changed file,
candidate kind, or count is baseline drift and must be fixed or deliberately
registered in the same change. This prevents moving a use to another location
or adding a second use inside an existing file from silently becoming allowed.

## Dispositions and ownership

`config/policy/regex-usage.json` is the repository policy source of truth. Each
row records its owner, source of truth, generator, consumer, proof, introduction
change, and expiry or follow-up.

- `migration-pending` reports an existing production candidate and assigns it to
  the appropriate backend or frontend migration owner. It does not block the
  initial baseline gate.
- `replace` identifies a production candidate that must use a simpler approach.
- `generated-contract-exception` covers regex emitted from a schema or generator;
  the source and generator remain authoritative and generated files are never
  hand-edited.
- `public-contract-exception` covers user-configured workflow regex behavior
  and other syntax that is part of a public workflow contract.
- `analysis-implementation-exception` covers regex required by diagnostics or
  repository analysis rather than product input validation.

Exceptions are narrow: they must identify a source of truth, owner, consumer,
and independent proof. An exception cannot be used to hide a new source file or
changed candidate count. A pending row must name a concrete follow-up; indefinite
pending entries are invalid.

## Enforcement and execution

The Python entrypoint is
`scripts/lint/py/architecture/check_regex_usage.py`; its `run_check()` returns
structured issues and its CLI owns output and exit status. The TypeScript
entrypoint is
`scripts/lint/ts/architecture/check-regex-usage.ts`; its `runCheck(root, scope)`
is pure and is used both standalone and by `run-ts-lints.ts`.

- `lint:architecture:regex-usage:backend` and
  `lint:architecture:regex-usage:frontend` report registered pending rows as
  warnings, while unregistered candidates, stale rows, invalid metadata, and
  baseline drift are errors.
- `lint:architecture:ts-custom` runs the frontend check once through the bounded
  TypeScript aggregate. The standalone frontend task is the public focused gate.
- `lint:repo:regex-usage:non-production` reports script and test candidates as
  errors. Its Task sets `ignore_error: true`, so these diagnostics are
  non-blocking: the task and aggregate build continue successfully. The check
  remains separate from the TypeScript aggregate because it scans both
  languages through dedicated entrypoints.

The guide TOML files and `config/lint/guides.gen.json` are generated metadata.
Run `task build:setup:generate:lint-guides` after changing guide metadata, then
run the relevant standalone checks and the default quality gate.
