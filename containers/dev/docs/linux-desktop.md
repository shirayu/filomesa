# Linux desktop notifications and sound

Compose Task commands automatically include `compose.linux-desktop.yaml` on
Linux desktop sessions where the host sockets and display session are ready.
This lets tools inside the dev container notify the host desktop or play a
sound, such as terminal agents that call `notify-send` or `paplay`.

Prerequisites on the host:

- `python3` for Compose detection in `auto` mode or when integration is
  `enabled`. The `disabled` mode does not require Python. The host check uses
  only the standard library; `mise.toml` records the recommended Python
  version but the helper does not enforce it.
- `XDG_RUNTIME_DIR` is set, for example `/run/user/1000`.
- `$XDG_RUNTIME_DIR/bus` exists for the user D-Bus session.
- `$XDG_RUNTIME_DIR/pulse/native` exists for PulseAudio-compatible sound,
  including PipeWire's PulseAudio socket.
- `DISPLAY` or `WAYLAND_DISPLAY` is set. Herdr requires one of them before it
  calls Linux system notifications.
- The dev container is trusted to access those host session sockets.

Check host prerequisites directly when diagnosing setup:

```bash
task --exit-code dev:desktop:check
```

The task calls the existing check script. You can also run it directly with
`python3 containers/dev/check_linux_desktop_integration.py`.
This host check also works with `python3-minimal`; notification and sound
checks run only inside the development container, where `python3` resolves to
the version selected by the repository's mise configuration.

Task detects the prerequisites before each Compose command. Set
`FILOMESA_DEV_DESKTOP_INTEGRATION=disabled` to omit the integration, or set it
to `enabled` to require Python and the host prerequisites and fail if they are
missing. In `auto` mode, missing `python3` emits a warning and skips desktop
integration; missing sockets or display variables continue to skip it
silently. macOS, Windows, and Linux sessions without these sockets continue
without the override. The Podman Quadlet installer uses the same detection
when it installs the dev unit; rerun install and restart the stack to change
the setting.

After the container starts, test the integration without Herdr from inside the
dev container:

```bash
task --exit-code dev:desktop:check
```

The override mounts two host session sockets into the `dev` service under
`/run/host-desktop`:

- `/run/host-desktop/bus` for desktop notifications through the user D-Bus
  session.
- `/run/host-desktop/pulse/native` for notification sounds through a
  PulseAudio-compatible server, including PipeWire's PulseAudio socket.

Because these sockets give container processes access to host desktop session
features, use this integration only with the trusted local dev container.

For Herdr, enable system toasts and sound in `~/.config/herdr/config.toml`:

```toml
[ui.toast]
delivery = "system"

[ui.sound]
enabled = true
```

If Herdr is already running, reload the config after editing it:

```bash
herdr server reload-config
```
