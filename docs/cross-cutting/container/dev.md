# Cross-Cutting / Container / Development

The development container is the supported environment for changing this
repository. It keeps toolchain versions, services, ports, and generated
artifacts consistent with CI expectations. See
[the shared container design](topology.md) for the bootstrap and credential
contract common to both deployments.

## Host Environment

The development stack runs Linux containers and bind-mounts the repository
checkout into `/repo`. Use these host/runtime combinations:

| Host | Supported development runtime | Notes |
| --- | --- | --- |
| Linux | Docker Compose, rootless Podman Compose, or rootless Podman Quadlet | Compose adds the Podman overlay automatically. Quadlet requires a user systemd session. |
| macOS | Docker Desktop Compose | Keep the checkout on a filesystem shared with Docker Desktop. Podman Desktop is not covered by the development runtime contract. |
| Windows | Docker Desktop Compose from WSL 2 | Enable Docker Desktop integration for the WSL distribution and keep the checkout in the WSL filesystem. Podman Desktop is not covered by the development runtime contract. |

When Docker Desktop and Podman are both installed on macOS or Windows, select
Docker explicitly with `FILOMESA_DEV_ENGINE=docker`; the host task otherwise
prefers Podman whenever its CLI is available. Production Podman Desktop support
is a separate runtime target and does not establish development support.

## Contract

- run project tasks from inside the dev container;
- keep the container's uv environment in the bind-mounted checkout under
  `.venv-container`, separate from the host's `.venv`;
- keep host-side `.env` files out of application containers unless a service
  explicitly forwards the variables it consumes;
- update Compose/env examples when changing a developer-facing service contract;
- keep `compose.yaml` engine-neutral: Podman-only settings (`userns_mode:
  keep-id`, SELinux relabeling) belong solely to the `compose.podman.yaml`
  overlay, and Docker runs the base file alone;
- name locally built FiloMesa images with the `localhost/` namespace so Podman
  Quadlet resolves them from local storage instead of Docker Hub;
- keep the development runtime image tag separate from the development
  toolchain and production image tags because Compose and Quadlet deployments
  may share a Podman image store;
- keep Compose as the shared service and image contract. The optional rootless
  Podman Quadlet files are a separately maintained systemd startup path and
  must preserve Compose's dependency conditions and named-volume identities;
- do not treat container defaults as production secrets or deployment policy.

### Host Python Tooling

The `.venv-container` interpreter belongs to the development container and may
point at a Python path that does not exist on the host. Prefer running the
repository gate inside the development container. If host-side Python checks
must run and `.venv-container/pyvenv.cfg` names an unavailable interpreter,
recreate that locked environment with the active mise Python:

```bash
UV_PROJECT_ENVIRONMENT=.venv-container uv sync --locked --python "$(mise which python)"
```

This updates only the generated virtual environment. It does not change the
repository's dependency lock.

The Quadlet path owns only Podman user-systemd lifecycle integration. It uses
the existing Compose project volume names so retained development data remains
available when switching start methods. Compose and Quadlet must not run at the
same time because they publish the same ports and write the same volumes.

Installing Quadlet units does not enable login startup; developers opt in or
out with the development target's enable and disable tasks. Enabling prepares
the local development images first, and the target reports failure if any
required development service does not start. Production lifecycle remains
separate and is not included in this user target.

The dev container additionally exports the bootstrapped credentials as shell
environment variables inside the container (in addition to the `*_FILE`
paths every service consumes), so interactive tooling and ad hoc commands
can use them directly without reading the secret files themselves.

For the full service/volume inventory, see
[the shared container design](topology.md#services-and-volumes).

For setup and lifecycle commands, see
[`containers/dev/README.md`](../../../containers/dev/README.md).
