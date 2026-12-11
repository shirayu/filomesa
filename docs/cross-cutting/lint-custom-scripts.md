# Custom Lint Scripts

Third-party linters (ruff, biome, pyright) catch language-level issues. They
cannot know this codebase's own contracts — Clean Architecture boundaries,
provider ownership, generated-contract consumption. Custom lint scripts under
`scripts/lint/{ts,py}/<group>/` exist specifically to encode those
project-specific rules as machine-checked gates instead of leaving them as prose
that erodes.

See [Lint Strategy](lint-strategy/README.md) for how these scripts are grouped into
`lint:*` tasks and what each group protects.

## Naming: `check-` vs `checker` vs `lint`

These three words own different layers and are not interchangeable:

- `lint` names the genre of the whole tool family: the top-level `scripts/lint/`
  directory and shared infrastructure (`scripts/lib/lint-runner.ts`, the
  `lint_guides` metadata packages). Never use it in an individual check's file
  or directory name.
- `check-`/`check_` prefixes every public entrypoint — the file that Taskfile,
  `run-ts-lints.ts`, or a guide toml's `source` field invokes directly and that
  reports a contract violation through its exit code. This holds whether the
  entrypoint is a single file or a thin wrapper around a larger implementation;
  there is no exception.
- `checker`/`_checker` names internal implementation and shared building
  blocks that are not themselves an entrypoint: files inside a
  `scripts/lint/{py,ts}/<group>/<name>/` subdirectory, or reusable
  implementation packages under `scripts/packages/`. A checker implementation
  large enough to need its own subpackage belongs under `scripts/packages/`,
  imported by a thin `check-`/`check_` entrypoint in `scripts/lint/{py,ts}/`
  — it does not live directly under `scripts/lint/{py,ts}/<group>/` on its own.
- `linter` is not used anywhere in this codebase's naming and should not be
  introduced. `lint` already names the mechanism and `check`/`checker` already
  name the individual rule and its implementation; a fourth synonym adds
  vocabulary without adding a distinction.

`task lint:repo:lint-naming` enforces the entrypoint-prefix and checker-placement
parts of this mechanically; see `check_lint_naming.py`.

## Adding A New Custom Lint Script

A new TypeScript custom lint (Python follows the equivalent pattern under
`scripts/lint/py/<group>/` and `Taskfile.lint.<group>.yml`) touches five places,
because each reflects one part of "runnable standalone" + "part of the bounded
aggregate" + "discoverable via `task -a`":

1. `scripts/lint/ts/<group>/[<subgroup>/]<name>.ts` — implements
   `runCheck(rootDir)` returning `Issue[]`, and calls `runCli`/`isCli` from
   `scripts/lib/lint-runner.ts` for standalone execution. `runCheck()` must be
   pure and only return issues, with no side effects or `process.exit` — that
   purity is what lets it also run inside the bounded aggregate process
   alongside other checks. A group with several densely-interdependent files
   (shared internal imports, not just a shared `lint:*` task) may nest them
   under a `<subgroup>/` directory named after the shared concern, matching
   `contracts/semantic-types-frontend/` and `contracts/closed-contract-widening/`.
2. `scripts/lint/guides/<category>/<name>.lint-guide.toml` — the guide
   metadata (see below).
3. `scripts/lint/ts/repo/run-ts-lints.ts` — import `runCheck` and register it in
   `runnerByScript` so it runs as part of the bounded aggregate process
   (`lint:architecture:ts-custom`, `lint:contracts:ts-custom`, etc.).
4. `config/lint/ts-groups.json` — add `{ task, script }` under the matching
   group so the aggregate task and the standalone task both know about it.
5. The group's `Taskfile.lint.<group>.yml` section file and
   `taskfiles/Taskfile.vars.yml` — add the standalone task (for direct/manual
   runs) and its `FILE_SCRIPT_*` path variable.

For Python lint entrypoints, expose a top-level `run_check()` and call it from
`main()` so tests and repo tooling have a stable detection entrypoint without
driving CLI argument parsing. New checks should prefer returning structured
issues from `run_check()` and leaving formatting and exit-code handling in
`main()`; legacy output formatting can be moved as a separate cleanup.
`repo:lint-entrypoint-structure` flags common direct spellings of process
termination (`raise SystemExit`, `sys.exit(...)`, bare `exit(...)`/`quit(...)`)
written directly in a `run_check()` body as a best-effort heuristic for this
common authoring mistake; it does not analyze indirect or aliased calls.

After wiring all five, run `task build:setup:generate:lint-guides` to refresh
`config/lint/guides.gen.json`, then `task lint:repo:lint-guides` to confirm the
artifact and `AGENTS.md` are in sync (see below).

Mirror an existing script for the exact shape expected in each of these files;
`check-frontend-singleton-effects.ts` and `check-frontend-hidden-query.ts` are
representative examples of a standalone AST-walk checker with this wiring.

## Lint Guide Metadata

A custom check enforces a rule; the paired `.lint-guide.toml` explains it —
to a human skimming lint output, and to an agent that needs to internalize
the rule without reading the checker source. Fields:

- `id`, `source`, `task`: identity and wiring, checked against the Taskfile
  and script inventory.
- `category`: which `lint:*` group (see [Lint Strategy](lint-strategy/README.md)) the
  rule belongs to.
- `priority`: exposure level, not enforcement severity — the underlying check
  always runs regardless of `priority`. See below.
- `audiences`: who the guide is written for (`agent`, `human`, `maintainer`).
- `title`, `summary`: short guide text. `summary` is what gets rendered into
  `AGENTS.md` when the guide qualifies (see below), so it must read as a
  standalone principle, not an implementation note.
- `docs`: paths under `docs/` with the full rationale. Put the specific
  "why this rule, why this boundary" narrative here, not in `summary`.
- `checks`, `tags`: cross-references and search metadata.

### `priority` Controls `AGENTS.md` Exposure

`task tool:guide:lint:agent` renders `summary` for every guide where
`audiences` includes `agent` and `priority` is `critical` or `high`. That
render is what `AGENTS.md`'s "Key Lint Rules" section must match verbatim;
`task lint:repo:lint-guides` fails if it drifts.

`AGENTS.md` loads into every agent session unconditionally, so treat
`critical`/`high` as a scarce resource:

- Use `critical`/`high` only for rules general enough to state as a portable
  principle an agent should carry into unrelated future work (e.g. "app-global
  effects need an owner").
- Use `medium`/`low` for rules scoped to one feature, one file pattern, or one
  past incident. Put the specific rationale in the owning architecture doc
  (linked through `docs`) instead of inflating `summary` to agent-audience
  breadth. `task tool:guide:lint:full` surfaces the detail on demand.
- When in doubt, start at `low`. Promoting a guide later is cheap; an
  `AGENTS.md` padded with narrow rules stops being readable and defeats its
  own purpose.

### Workflow For Changing A Guide

1. Edit the `.lint-guide.toml`.
2. Run `task build:setup:generate:lint-guides` to regenerate
   `config/lint/guides.gen.json`.
3. Run `task tool:guide:lint:agent` to see the exact expected `AGENTS.md`
   content.
4. Update `AGENTS.md`'s "Key Lint Rules" section to match that output
   verbatim (add, remove, or reorder lines as needed).
5. Run `task lint:repo:lint-guides` to confirm.
