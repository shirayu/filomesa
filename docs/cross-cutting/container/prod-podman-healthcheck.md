# Cross-Cutting / Container / Production / Podman Healthcheck Risk

Part of the [production container contract](prod.md).

The production dependency graph (see [Deployment Contract](prod.md#deployment-contract)) relies on Compose healthchecks, which Podman
runs through the container runtime's `exec` path. With crun 1.31 and a Podman
release without the upstream `exec` clamp for `oom_score_adj` (fixed in
Podman 5.8.11 and 6.2.1; earlier builds such as 5.8.10 lack it), `exec` can fail with
`crun: write to /proc/self/oom_score_adj: Permission denied` for containers
created through Compose over the Podman API socket. Every healthcheck then
fails even though the service is healthy, `service_healthy` dependencies never
resolve, and `up` stops with `dependency failed to start`. Containers started
directly with `podman run` (for example the development Quadlet units) do not
show the failure in the verified setup.

Supported Podman versions: on macOS and Windows (Podman Desktop with a Podman
machine), the supported minimum is Podman 5.8.11 in the 5.8 series or 6.2.1 or
later, for both the client and the machine (`podman version` reports both).
Earlier releases, including 6.0, 6.1, and 6.2.0, are unsupported. This minimum
follows the upstream fix, not an observed failure on those platforms: the fix
is listed in the 5.8.11 and 6.2.1 release notes, and its backports target only
the 5.8 and 6.2 branches (see the upstream references below). On Linux, the
production guide keeps Podman instructions at a symptom-driven tip with the
workaround below rather than a version gate.

This is an upstream runtime regression, not a Compose definition defect, so the
Compose files carry no workaround. Prefer upgrading to a Podman release that
includes the fix. Until then, run the Podman API service for the Compose
session with a temporary `containers.conf` that selects another OCI runtime
such as runc, and point `DOCKER_HOST` at that service's socket. Do not change
persistent host Podman configuration, and keep operating the stack through the
same service because containers record the runtime they were created with.
Verify with a disposable Compose project before relying on the override.

Upstream references:

- [containers/crun#2466](https://github.com/containers/crun/issues/2466):
  crun 1.31 `exec` fails with `oom_score_adj` `Permission denied` under a
  systemd user manager.
- [podman#30243](https://github.com/podman-container-tools/podman/pull/30243):
  clamp `podman exec` `oom_score_adj` when it is too low.
- [podman#30254](https://github.com/podman-container-tools/podman/pull/30254):
  the v5.8 backport of that fix.
- [Podman releases](https://github.com/podman-container-tools/podman/releases):
  the 5.8.11 and 6.2.1 notes list the fix.
