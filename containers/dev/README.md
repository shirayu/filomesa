# Development container

For the container's design and maintenance contract, see
[`docs/cross-cutting/container/dev.md`](../../docs/cross-cutting/container/dev.md).

## Start the development stack

Provisioning credentials and runtime secrets are created in separate persistent
`filomesa-provisioning-state` and `filomesa-runtime-state` volumes on first
startup. Existing development environments use the previous shared volume and
must be recreated before starting this version. The new bundle contract rejects
the old layout rather than migrating it.

For an existing Compose environment, stop the stack and remove its old
deployment-state volume with the same container engine, then start the stack
again. With Docker Compose:

```bash
task dev:compose:down
docker volume rm dev-filomesa_filomesa-deployment-state
task dev:compose:up:localhost
```

For Quadlet, stop the target and remove the old deployment-state volume with
Podman before running `task dev:quadlet:up`:

```bash
task dev:quadlet:down
podman volume rm dev-filomesa_filomesa-deployment-state
task dev:quadlet:up
```

Choose by host and how you want to manage the stack:

- **macOS or Windows:** use Compose.
- **Linux with Docker or Podman Compose:** use Compose.
- **Linux with rootless Podman and user systemd:** use Quadlet only if you want
  systemd to manage the containers. Login auto-start is optional.

Compose and Quadlet are alternatives. Stop one before starting the other; they
share the same database and object-storage volumes.

Host lifecycle operations require Git, Task, and the selected container engine.
On Linux, Compose desktop integration in its default `auto` mode also uses
`python3` to check the host session; `enabled` requires it, while `disabled`
does not. Quadlet installation uses `python3` and requires Linux, rootless
Podman, and a user systemd session with `systemctl` and `journalctl`. The
recommended Python version is the one in `mise.toml`; the host helpers use only
the standard library and do not enforce a specific Python 3 version. `mise` is
one way to install the recommended tools, not a requirement for container
lifecycle operations.

### Compose (Docker or Podman)

Run these commands from the repository root. Task chooses Podman when installed,
otherwise Docker:

```bash
task dev:compose:build
task dev:compose:up:localhost
```

`dev:compose:build` builds the FiloMesa development images. `dev:compose:up:localhost`
starts the stack. To select an engine explicitly, set
`FILOMESA_DEV_ENGINE=docker` or `FILOMESA_DEV_ENGINE=podman`. Task adds the
Podman-specific Compose settings automatically; do not select Podman settings
when using Docker.

### Rootless Podman Quadlet (Linux only)

Use Quadlet only on Linux with rootless Podman and a user systemd session:

```bash
task dev:quadlet:build
task dev:quadlet:install:localhost
task dev:quadlet:up
```

`dev:quadlet:build` builds the same FiloMesa images with Podman, retains them
with stopped image-pin containers, and pre-pulls PostgreSQL and SeaweedFS
images. The image pins keep `podman image prune -a` from removing the local
images while the development stack is stopped. Remove the two containers named
`filomesa-dev-image-pin-runtime` and `filomesa-dev-image-pin-dev` when you
intentionally want to prune those images. Quadlet pulls external images only
when they are missing. Locally built FiloMesa images use the `localhost/`
namespace and are resolved from local storage. Installing does not enable
startup at login. Opt in with `task dev:quadlet:enable`; this task builds and
pulls the required images before enabling the development target.
Disable login startup with `task dev:quadlet:disable`. The target fails when a
required development service does not start. Use `task dev:quadlet:status`,
`task dev:quadlet:logs`, and `task dev:quadlet:down` to manage the stack.

Quadlet does not recreate a running container when its pinned image changes,
so a unit that was not stopped keeps its old image. `task dev:quadlet:up` and
`task dev:quadlet:status` run `task dev:quadlet:verify-images`, which compares
each running long-lived container's image with the image its unit file pins and
fails with the `systemctl --user restart <unit>.service` command for each stale
unit. It never restarts services itself.

Both methods use the same persistent database and object-storage volumes and
default ports, so run only one method at a time. Stop the active method before
switching; the start tasks reject a switch while the other stack is running.
Do not remove volumes when switching methods. Quadlet uses fixed
host ports 25432, 29000, and 25070–25073. Web ports bind to localhost by
default. Start Compose with `task dev:compose:up:tailnet`, or install Quadlet with
`task dev:quadlet:install:tailnet`, to bind them to the host's Tailscale IPv4
address. In tailnet mode, the setup screen is also reachable from the tailnet.
PostgreSQL and S3 host ports always bind to localhost.
Compose port overrides do not apply to Quadlet. The container-side service
ports match the development web ports; PostgreSQL and SeaweedFS keep their
standard container ports 5432 and 8333.

### Desktop sound and notifications

On Linux, both methods automatically enable host sound and notifications when
the required desktop sockets are available. macOS, Windows, servers, and
headless sessions skip this integration. To disable it for Compose commands,
set `FILOMESA_DEV_DESKTOP_INTEGRATION=disabled`. For Quadlet, set that variable
when installing, then restart the stack:

```bash
FILOMESA_DEV_DESKTOP_INTEGRATION=disabled task dev:quadlet:install:localhost
task dev:quadlet:down
task dev:quadlet:up
```

To verify the integration, run `task --exit-code dev:desktop:check` inside the
dev container. See [`docs/linux-desktop.md`](docs/linux-desktop.md) for details.

### Repository checkout

`/repo` in the dev container is a bind mount of the host checkout that contains
`containers/dev/compose.yaml`. Set `FILOMESA_DEV_REPO_DIR` to mount a different
host directory. The container runs as UID 1000: rootless Podman maps the host
user to it through `compose.podman.yaml` (`userns_mode: keep-id` plus SELinux
relabeling), while Docker uses `compose.yaml` alone and needs a host directory
owned by UID 1000. `node_modules` and the container's `.venv-container` are
created in the host checkout through the bind mount. The host's `.venv` remains
separate. Do not reuse either environment across different OS or CPU
architectures.

## Database setup

The stack creates the schema, database logins, and capability roles during
startup. From the host, enter the running container using the command for the
startup path you chose:

```bash
task dev:compose:exec -- dev zsh
```

For Quadlet, use:

```bash
podman exec -it systemd-filomesa-dev-dev zsh
```

```bash
/config/setup_dev.sh
cd /repo
task db:setup:dev
```

`/config/setup_dev.sh` installs the development toolchain. `task db:setup:dev`
waits for PostgreSQL, prompts for the administrator password, completes setup,
and runs the runtime diagnostics; it is safe to run again. If the database
volume predates this bootstrap flow, recreate the disposable development
database volume before retrying.

### Recovering a schema-drifted database from the host

**Symptom:** `dev` never starts. `docker/podman ps -a` shows
`dev-filomesa-db-bootstrap-1` exited with a non-zero status, and its log
looks like this:

```bash
docker logs dev-filomesa-db-bootstrap-1
```

```txt
Schema drift – missing column: chat_sessions.import_source_hash
╭─ Database Verification Failed ───────────────────────────────╮
│ Database migration revision is not current.                  │
│ Status: known_older                                           │
│ Expected revision: d4e5f6a7b8c9                                │
│ Actual revision: <older retained revision>                    │
...
```

**Cause:** the retained database volume was provisioned by an older
checkout. The repository has since added an Alembic revision that the
volume's schema does not have yet.

**Why the normal fix does not work here:** the suggested `task db:upgrade`
command only works from inside the `dev` container, but `dev` depends on
`db-bootstrap` completing successfully, so it cannot start while this
error is happening. You cannot `docker exec` into a container that never
started.

If the stack is running under Quadlet, stop it before using this Compose-based
recovery task, then start it again after the migration:

```bash
task dev:quadlet:down
task db:upgrade:dev
task dev:compose:down
task dev:quadlet:up
```

**Fix — run this one command from the host, in the repository root:**

```bash
task db:upgrade:dev
```

It runs `compose run --rm db-bootstrap` under the hood, so it works the same
way on Docker Compose and Podman Compose; set `CONTAINER_ENGINE=podman`
before running it if the deployment uses Podman (the script then layers
`compose.podman.yaml` automatically). Compose resolves
`db-bootstrap`'s `depends_on`, so this also starts `db` and
`secret-bootstrap` if they are not already running. It automatically does
everything below, so you do not have to do it by hand:

1. Shows the pending Alembic revision(s) that will be applied.
2. Asks `Apply the plan above with --confirm-quiesced? [y/N]` — type `y`
   to continue, anything else aborts safely without changing the
   database.
3. Applies the migration.
4. Re-runs `db-bootstrap` and prints its log so you can confirm it now
   succeeds.
5. Restarts `dev` (and the rest of the Compose stack).

This host recovery command needs Task, a shell, and the selected container
engine, but does not invoke host Python or `uv`. Its engine selector is
`CONTAINER_ENGINE` and defaults to Docker. This differs from the development
Compose Tasks, which prefer Podman when it is installed and use
`FILOMESA_DEV_ENGINE` for explicit selection.

This only works when the database volume is merely behind the current
schema (a normal, retained-database upgrade). If the volume predates the
provisioning path entirely, `task db:upgrade:dev` will not help — recreate
the disposable development database volume instead (see "First setup"
above).

## Compose lifecycle

Use the same Compose files and the `dev-filomesa` project name for every
lifecycle command; editing a Compose file does not stop, update, or remove an
existing container by itself.

Stop the development project when the work session is complete (preserves
named development volumes):

```bash
task dev:compose:down -- --remove-orphans
```

When a service command, mount, or dependency changes, reconcile the running
project, including every override used at startup:

```bash
task dev:compose:up:localhost -- --force-recreate
```

These Task commands select the configured engine and apply the Podman overlay
when needed. They also automatically select the Linux desktop override when
the host session supports it; set `FILOMESA_DEV_DESKTOP_INTEGRATION=disabled`
to omit it during a lifecycle command.

If a service was renamed or removed from the Compose files, `up` alone does
not guarantee removal of its old container: run `down --remove-orphans`, or
inspect and remove the exact old container before removing any volume it
references (a volume cannot be removed while a container references it):

```bash
docker ps -a --filter volume=VOLUME_NAME
docker volume inspect VOLUME_NAME
docker volume rm VOLUME_NAME
```

Remove only the confirmed stale volume. Do not use `down --volumes`,
`docker volume prune`, or a host-wide prune command unless the development
database and SeaweedFS data may be discarded.

For the one-shot re-provisioning procedure used to cut an existing experiment
over to a new deployment-state/home volume layout, see
[`docs/cutover.md`](docs/cutover.md).

## Further topics

- [`docs/linux-desktop.md`](docs/linux-desktop.md): Linux desktop
  notification/sound integration for tools such as Herdr.
- [`docs/cutover.md`](docs/cutover.md): disposable FiloMesa cutover procedure
  for an existing experiment.
- [`docs/setup-screen-check.md`](docs/setup-screen-check.md): inspecting the
  setup and unavailable-service screens, and provisioning/runtime database
  credential ownership.
- [`docs/remote-access.md`](docs/remote-access.md): accessing the frontend
  dev server from a non-localhost host, and the manual UI check login user.
- [`docs/agent-cli-tools.md`](docs/agent-cli-tools.md): installing the Claude
  CLI, Codex, and GitHub Copilot CLI inside the dev container.
- [`docs/test-runner-cpu.md`](docs/test-runner-cpu.md): capping Vitest/pytest
  worker counts via `TEST_MAX_WORKERS`.
