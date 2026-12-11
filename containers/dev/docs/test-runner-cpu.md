# Limiting test runner CPU usage

On hosts with many logical cores, Vitest's thread pool and pytest-xdist's
`-n auto` both default to using nearly all of them, which can make the dev
container's CPU usage spike and slow down other work happening at the same
time (editor, LSP, other `task` commands). Set `TEST_MAX_WORKERS` in your
shell's interactive startup file (e.g. `~/.zshrc` inside the container) to
cap both, leaving a few cores free for everything else:

```bash
export TEST_MAX_WORKERS=28
```

`task test:*` reads this to cap pytest-xdist's `-n` value and Vitest's
`--maxWorkers` option. This is a per-machine preference, not a repository
setting, so it is not pinned in `vitest.config.ts` or the Taskfiles' defaults,
and each contributor tunes it to their own host's core count. Leave it unset to
keep the default full-core parallelism.
