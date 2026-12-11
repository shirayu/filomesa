---
name: browser-check
description: Start an isolated local application check and investigate it through authenticated API requests or Playwright UI checks.
---

# browser-check

Use `launcher.py` for a complete agent check. It defaults to a local fake
OpenAI-compatible upstream and retains the run directory for inspection:

```bash
uv run python .agents/skills/browser-check/launcher.py \
  --script /path/to/check.jsonl
```

Port bind races are retried up to three times by default. Set
`--port-retries <count>` to override the retry count (0-10); only a confirmed
port conflict is retried.

The JSONL script is one strict JSON object per line. For example:

```jsonl
{"op":"nav","path":"/"}
{"op":"reload"}
{"op":"wait_for","selector":"[data-testid=chat-input]"}
{"op":"fill","selector":"[data-testid=chat-input]","value":"Japanese text with spaces and \"quotes\""}
{"op":"press","selector":"[data-testid=chat-input]","key":"Enter"}
{"op":"hover","selector":"[data-message-id]"}
{"op":"scroll_into_view","selector":"[data-testid=chat-input]"}
{"op":"scroll_by","x":0,"y":500}
{"op":"scroll_by","selector":"[data-testid=chat-log]","x":0,"y":500}
{"op":"screenshot","name":"screenshots/chat.png"}
{"op":"eval","script":"return document.querySelector('[data-testid=chat-input]').getBoundingClientRect().width;"}
```

`eval` is diagnostic-only: `script` runs as a function body (write `return` to get a
value) and its result is only printed to `driver.log`, never compared or asserted on.
Prefer a dedicated op when the check only needs one fixed operation; reach for `eval`
for one-off DOM inspection such as cross-element layout geometry that no existing op
covers.

The runtime contract and validation rules are owned by
`.agents/skills/browser-check/contract.py`; the stable design and
operational contract is [browser-check documentation](../../../docs/cross-cutting/browser-check.md).

## Safety conditions

- Use an isolated private port pair. Do not probe or kill the shared `25070`/`25071` development pair.
- Fake startup is accepted only with `NODE_ENV=development`, `FILOMESA_BROWSER_CHECK_ALLOW=1`, a non-reload server, and an HTTP loopback `/v1` URL.
- The launcher owns and cleans only its child process groups, its secret path, and the run user recorded in its receipt. It never copies credentials into the run directory.
- The driver's exit code already reflects browser console/page errors: it fails
  even when every scripted step completes, so a nonzero exit is sufficient to
  treat a check as failed. Still inspect `driver.log` for the reported
  `CONSOLE`/`PAGEERROR` lines to diagnose a failure.
- Keep the run directory and inspect `driver.log`, backend/frontend/fake logs, screenshots, and `run.json` after a check. Do not print or commit credential files.
- A raised step (timeout, missing element) leaves a `failure-<timestamp>.<hex>.{png,html,txt}` triplet under `<run directory>/artifacts/`; check it before re-running.
- For an explicit integration check use `--upstream real --credentials <path>`. Real mode does not start the fake upstream and requires `--scenario normal`; credentials must be supplied explicitly.
- If `run.json` reports `db_deleted/storage_pending`, retry only its storage cleanup with `--retry-receipt <path>` after inspecting the retained artifacts.

The default fake mode does not require a persistent user. The launcher creates
an execution-scoped temporary user and removes it during normal cleanup, so do
not create the fixed manual UI check user as a fake-mode prerequisite.

For real-mode integration checks or manual UI checks, create or reuse the fixed
user only when that check needs it, then pass its credentials explicitly:

```bash
task db:check:runtime-write
task dev:backend:manual-ui-check-user-create
uv run python .agents/skills/browser-check/launcher.py \
  --upstream real \
  --credentials /home/appuser/.local/state/filomesa/manual-ui-check-user.json \
  --script /path/to/check.jsonl
```

The fixed username is `manual-ui-check-user`. Its credentials are stored at
`/home/appuser/.local/state/filomesa/manual-ui-check-user.json`; the tool also
uses `manual-ui-check-user.lock` for serialized create/delete operations. The
former `dev-debug-user` state is not read or migrated. Remove the old user
through the normal admin flow (or recreate a disposable database), remove any
old credential/lock files, and run the new create command when migration is
needed. See the dev-container README for the ownership and deletion rules.
