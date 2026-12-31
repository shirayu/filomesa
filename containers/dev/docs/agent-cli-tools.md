# Agent CLI tools

## Claude CLI

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

## Codex

```bash
pnpm install -g @openai/codex
codex login
```

Copy the url and access there by the host browser.
After login, copy the callback URL and run the following command.

```bash
curl curl -iL  {URL}
```

### Personal host mounts

Keep machine-specific mounts, such as a directory of Codex profiles, out of the
repository. With Quadlet, add them in a drop-in that the installer does not
overwrite, for example
`~/.config/containers/systemd/filomesa-dev-dev.container.d/codex-profiles.conf`:

```ini
[Container]
Volume=/path/to/codex-profiles:/opt/codex-profiles:ro
```

Restarting the unit ends the processes running in the dev container:

```bash
systemctl --user daemon-reload
systemctl --user restart filomesa-dev-dev.service
```

`/config/setup_dev.sh --personal-config` links profiles mounted at
`/opt/codex-profiles`. To link them without running it, use this command inside
the container:

```bash
ln -sfn /opt/codex-profiles/*.config.toml "${CODEX_HOME:-$HOME/.codex}/"
```

## GitHub copilot CLI

```bash
pnpm i -g install '@github/copilot'
```

```console
$ copilot
/login
```
