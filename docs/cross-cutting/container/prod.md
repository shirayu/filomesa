# Cross-Cutting / Container / Production

The production Compose deployment runs the application image as a set of
narrowly-scoped services around a bundled or externally-owned dependency set
(database, object storage). It is not a development environment: it has no
dev toolchain, no `.env` convenience path, and no source bind mounts. See
[the shared container design](topology.md) for the bootstrap and credential
contract common to both deployments.

The standard bundled deployment uses Linux containers and supports Docker
Compose v2 and rootless Podman Compose on Linux. Podman uses a separate image
and volume store; switching engines does not transfer deployment data. For
Podman, use the Docker Compose CLI provider and a Compose release that supports
`!override` (2.24.4 or newer).

Host/runtime support status, Windows Podman Desktop setup, and the disposable
acceptance command are documented in the
user container runtime guide on the FiloMesa website. CI checks production
Compose configuration resolution with Docker Compose and runs the disposable
production acceptance on Linux rootless Podman using the pinned Docker Compose
CLI provider. The acceptance covers setup, login, restart, external-S3 mount
permissions, and failed-bootstrap checks. macOS Podman Desktop runtime
execution is not a CI gate. Windows Podman Desktop bundled acceptance is
required before relying on that runtime; it passed on 2026-12-03 with a WSL 2
rootless machine. External-S3 host path mounting remains best-effort: the
machine cannot see paths that exist only in the operator's own WSL 2
distribution. The acceptance runner needs `podman` as an executable on `PATH`
(not a shell alias), a Playwright Chromium install, and, on Windows, a
temporary directory (`TMPDIR`) on a path shared with the machine.
Build the production image from the current checkout before running the
acceptance; the runner starts services but does not build
`localhost/filomesa-prod:latest`, so a stale local image can omit current modules.

## Contract

- the externally-facing application service runs with a read-only root
  filesystem, a non-root user, and no new privileges; anything the process
  writes goes to `tmpfs` or the operator-provisioned state volume, not the
  image filesystem;
- object storage is pluggable: a bundled storage backend is the default, and
  an operator may substitute an external, independently-owned storage
  endpoint and credentials without changing application code;
- production builds carry the full source commit SHA in the OCI revision label
  and runtime build information; builds without an explicit revision report
  `unknown`, which is not a reproducible-build attestation;
- the locally built application image uses the `localhost/` namespace so
  Podman resolves it from local storage; external dependency images keep their
  registry-qualified references. Its `localhost/filomesa-prod:latest` tag is
  separate from development image tags because both deployments may share a
  Podman image store;
- do not treat bundled storage/database images as production-hardening
  policy on their own; TLS termination, backup, and network exposure remain
  operator-owned deployment decisions outside this Compose file.

For the full service/volume inventory, see
[the shared container design](topology.md#services-and-volumes).

For the paired development contract, see [`dev.md`](dev.md). Related pages:
[build and compatibility](prod-build.md) and the
[rootless Podman healthcheck risk](prod-podman-healthcheck.md).

## Deployment Contract

The canonical production Compose definition is
`containers/prod/compose.yaml`; operators invoke it explicitly with
`docker compose -p filomesa -f containers/prod/compose.yaml`. Its project name is
fixed as `filomesa` in the Compose definition so that named volumes and
containers remain attached to the same deployment. The production definition
owns the dependency graph from secret bootstrap through PostgreSQL, bundled
SeaweedFS, database bootstrap, setup-web, the phase gateway, the media-transform
service, and the normal application. The `app` and `media-transform` services
share a private internal network. The transform service has no database or
storage network, credentials, persistent mounts, or published port; both
services have explicit CPU and memory limits. The phase gateway is the sole host-facing owner of the default
`127.0.0.1:26100` publish (the container-internal port stays 41000): it forwards pending installations to setup-web and
forwards completed installations to the normal application. Once the gateway
has received any HTTP response from the app in its process lifetime, it
latches that success in process-local state and stops querying setup-web for
subsequent requests (including `/setup/` paths), forwarding them to the app
directly instead; the latch does not persist across process restarts or
separate workers. The host binding and host-side port are controlled by the
Compose-owned `FILOMESA_BIND_ADDRESS` and `FILOMESA_PORT` variables; their
defaults keep the service on localhost at host port 26100, outside the Linux
ephemeral port range. Set `FILOMESA_PORT=41000` to keep the previous host port.
Binding to `0.0.0.0` is
an explicit operator choice and requires host firewall controls.

The phase gateway trusts forwarded headers only from `FILOMESA_PROXY_PEER`.
When unset, Compose keeps uvicorn's loopback-only defaults `127.0.0.1` and
`::1`. For a reverse-proxy deployment, set it to that proxy's peer address or a narrow CIDR
(IPv4 `/24` or narrower, IPv6 `/64` or narrower). The gateway rejects
wildcard, all-address, and broader network values during startup.
The application uses Secure authentication cookies by default, so production
HTTPS does not need a cookie override. A production app reached over plain HTTP
from a non-local hostname cannot use those cookies; use HTTPS for that access.

The setup claim operator command accepts the operator database URL either as
an explicit argument or through the owner-only
`--database-url-file /run/filomesa-provisioning/database/operator/database-url` input used by
production Compose. The file form is the standard container caller because it
keeps the operator credential out of process arguments and Compose environment
values.

Compose does not receive operator secrets. The secret-bootstrap one-shot
service runs `filomesa bootstrap compose-secrets`, which creates or validates
separate versioned provisioning and runtime secret bundles. It materializes
provisioning and operator URL files in `filomesa-provisioning-state` and the
runtime URL in `filomesa-runtime-state`. Bootstrap is the only writer;
consumer services mount state read-only. The bundle file sets and paths are
owned by the Python bootstrap contract and Compose wiring; Compose owns the
service graph and volume mounts. `db-bootstrap`
consumes the owner provisioning URL to initialize an empty database or verify a
retained database, then provisions the capability logins. It does not migrate
or repair a retained database. Verification failures stop startup and report
the mismatch without retrying fresh initialization. The operator URL is
generated once in provisioning state and retained owner-only for setup claim
operations. PostgreSQL reads provisioning state; `db-bootstrap` reads both
volumes to access the runtime write-epoch token; storage services, `setup-web`,
and `app` read runtime state only.

`runtime-epoch-recovery` runs after PostgreSQL is healthy and before
`db-bootstrap`. For a retained database whose active epoch digest does not match
the runtime token, it adopts the runtime write-epoch token from the read-only
legacy deployment-state volume only when that token's digest matches the active
epoch, and writes it owner-only and atomically into runtime state. Empty
databases and already-matching tokens are left unchanged. When no matching
token is available it stops startup without changing the database or any
secret, and reports that the data is retained. It never rotates the epoch, never
reads other files from the legacy volume, and never prints token values. The
database and its runtime secrets are one durable deployment state: restore both
together, and use the ordered cutover workflow when the token is lost.

Setup-web and the normal app receive only the runtime URL and their own
file-based settings. Neither can read provisioning or operator credentials.
The setup claim CLI consumes the separate operator URL
and binds the operator capability role. The bundled SeaweedFS initializer runs
`filomesa storage provision` in a separate one-shot service using the
application image. It is an explicit provisioning step, not application
startup repair; the external-S3 overlay disables that service and leaves
bucket lifecycle ownership with the operator.

After `db-bootstrap` has created `system_config` and PostgreSQL is running, add
a public origin with the provisioning URL file:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml run --rm --no-deps \
  -e FILOMESA_DATABASE_URL_FILE=/run/filomesa-provisioning/database/provisioning/database-url \
  db-bootstrap filomesa db server-config add-origin https://public.example
```

The normal app depends on setup-web completing successfully. Setup-web serves
while installation is pending, sends its success response before requesting a
graceful exit, and exits immediately on a completed installation after a
restart. The normal app exposes `/health` as liveness and `/ready` as the
startup-admission signal.

Move from setup to the normal app with
`up -d --no-recreate phase-gateway app`. The unchanged database and storage
services keep their containers; Compose still restarts the completed one-shot
services that `app` depends on, so they must tolerate a rerun. `--no-recreate`
is required on rootless Podman with the Docker Compose provider: a plain `up`
recreates every running service there, because Podman's Docker-compatible API
reports a network name instead of a network ID. The acceptance script runs
this exact command and fails when the database or storage container identities
change across it.

Storage provisioning (`seaweedfs-s3-init`) starts only after `db-bootstrap`
completes. On rootless Podman, running the two one-shot services concurrently
made `db-bootstrap` fail name resolution intermittently.

The production image consumes the checked-in frontend contract artifacts
generated by `task build:setup:generate`; it does not own a second contract
generation pipeline. `containers/prod/Dockerfile` owns image assembly, while
the Compose file owns deployment wiring and runtime mounts. The packaged
workflow preset directory is an image-owned default at
`/opt/workflow_presets`. `FILOMESA_WORKFLOW_PRESETS_DIR` overrides the
directory (the dev container points it at the repository examples); presets
are read once at startup, and a missing directory fails startup with a
configuration error rather than falling back to an empty set. The
single-purpose runtime image installs its wheel into system Python and does
not use a separate virtual environment. The production image's Python, Node,
and uv versions match the resolved versions in `mise.lock`; the repository
lint contract owns this cross-file check. The frontend builder uses the pinned
pnpm version from `package.json`, while `mise.toml` remains a local toolchain
selector rather than a Docker build input. The image also contains a generated
third-party license inventory based on the modules in both production frontend
bundles, installed third-party Python distributions, and the final Debian
package inventory. `@lizenz/checker` supplies npm license declarations and
detected license files for packages in the built bundles. `pip-licenses` reads
Python license metadata and classifiers from the runtime environment. The
generator reads npm metadata in a disposable build stage; the final runtime
image receives only the generated inventory.
FiloMesa's own license is presented separately from this third-party inventory.
License text is stored once by SHA-256 and referenced by each inventory entry;
multiple license files for one package are retained together. If an npm or
Python package omits its notice but declares MIT, the artifact records the
pinned SPDX license text source and the standard MIT copyright placeholder;
this fallback is not a package-specific notice. Missing text for any other
license fails the image build. Debian package license labels come from the
declared `License` fields in each package's copyright metadata; all distinct
labels are retained. Packages in Debian `main` whose copyright file is
free-form text are labelled `Debian main (DFSG-free)`; the copyright text
remains the notice. Debian entries are not part of the license compatibility
check. Missing or conflicting license declarations, including any
`NOASSERTION`, fail inventory generation. Debian package entries link to
the declared homepage, falling back to the matching Debian package page. The
normal SPA static-file middleware serves the artifact at `/licenses.json`.

See [Build and Compatibility](prod-build.md)
for source revision metadata and the production image build command.

For local production-equivalent verification, use a distinct Compose project
name and keep it stable while its state is under test. A normal `down` removes
the project containers while preserving project state. `down --volumes` is
only for a disposable verification project because it removes its persisted
database, deployment state, and bundled storage data. Compose owns the exact
service and volume targets; do not replace this scoped teardown with a global
runtime prune. The external-S3 override leaves operator-managed external
storage outside this teardown boundary.

The default production Compose setup includes SeaweedFS and needs no host
directory for storage configuration. `containers/prod/compose.external-s3.yaml`
is an optional override for operators who already run an S3-compatible storage
service and want its credentials and bucket lifecycle to remain under that
service's operational ownership. The override disables bundled SeaweedFS,
loads an operator-owned `storage.toml` and optional credential files from
`FILOMESA_STORAGE_CONFIG_DIR`, and mounts that directory read-only into the
application. The container runtime must be able to access the host directory;
when it runs inside a desktop VM, the directory must be shared with that VM.
HTTPS termination, remote bind, retained database upgrades, and secret
recovery remain explicit operator operations; they are not standard Compose
startup side effects.

## Retained Database Schema Recovery Contract

A retained production database behind the repository's Alembic head fails
`db-bootstrap` verification, which blocks `setup-web`, `phase-gateway`, and
`app` through the `depends_on` chain (see [Deployment Contract](#deployment-contract)).
Recovery reuses the existing `db-bootstrap` service image; it does not add a
dedicated migration service or container. The user-facing quiescence, backup,
plan, apply, and restart procedure is in
the database recovery guidance in the FiloMesa website's advanced operations guide.
