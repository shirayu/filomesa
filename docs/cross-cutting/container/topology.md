# Cross-Cutting / Container / Topology

## Shared Design

Development and production Compose both build and run the same application
image (`containers/prod/Dockerfile`); development adds its own tooling
image on top rather than replacing the application image.

The Dockerfile also exposes a `runtime-light` target with the same user,
installed application, and console commands but no frontend assets or license
inventory. CI uses it through `containers/dev/compose.ci.yaml` for one-shot
commands (secret bootstrap, storage provisioning) so those jobs skip the
frontend build. It is not a deployable image.

### Startup Order

Both deployments bootstrap secrets, data stores, and provisioning from the same
owner and in the same order. The setup and application services (`setup-web`,
`phase-gateway`, `app`, and `media-transform`) run only in production Compose; see
[Services And Volumes](#services-and-volumes).

```mermaid
flowchart LR
    SecretBootstrap["secret-bootstrap<br/>(filomesa bootstrap compose-secrets)"] --> ProvisioningVolume[(Provisioning-state<br/>named volume)]
    SecretBootstrap --> RuntimeVolume[(Runtime-state<br/>named volume)]
    ProvisioningVolume --> DB[Database service]
    RuntimeVolume --> Storage[Object storage service]
    DB --> EpochRecovery["Runtime epoch recovery<br/>(runtime-epoch-recovery)"]
    EpochRecovery --> DBBootstrap["Database bootstrap<br/>(db-bootstrap)"]
    Storage --> StorageInit["Storage provisioning<br/>(seaweedfs-s3-init)"]
    DBBootstrap --> Setup["Setup service<br/>(setup-web)"]
    StorageInit --> Setup
    Setup --> Gateway["Host-facing phase router<br/>(phase-gateway)"]
    Setup -- "setup completes successfully" --> App["Normal application<br/>(app)"]
    App -- "private internal network" --> MediaTransform["Media parser service<br/>(media-transform)"]

    classDef bootstrap fill:#5b8def,stroke:#2f5fce,color:#fff
    classDef datastore fill:#3fae6a,stroke:#276e43,color:#fff
    classDef provisioning fill:#e0a72e,stroke:#a3760f,color:#fff
    classDef setup fill:#9b59b6,stroke:#6c3483,color:#fff
    classDef facing fill:#d9534f,stroke:#a12a26,color:#fff
    class SecretBootstrap bootstrap
    class DB,Storage datastore
    class DBBootstrap,StorageInit provisioning
    class Setup setup
    class Gateway,App facing
    classDef private fill:#566573,stroke:#273746,color:#fff
    class MediaTransform private
```

Colors mark service roles: blue for secret bootstrap, green for data stores,
amber for one-shot provisioning, purple for the setup-phase server, and red for
externally-facing services, and slate marks a private internal service.

A `secret-bootstrap`-class service invokes the `filomesa bootstrap
compose-secrets` command to materialize separate provisioning and runtime
secret bundles and their database URL files before any dependent service
starts.
No other service generates or derives its own secrets. Database and storage provisioning complete before `setup-web` starts. The
phase gateway starts once `setup-web` has started and remains the host-facing
service during initial setup. The normal app waits until setup has completed successfully, and the media
transform service is healthy before the app starts. Provisioning and setup
completion are separate conditions; the
gateway does not wait for setup completion before serving the setup phase.

### Secret Bundle Lifecycle

Bundle creation is fail-closed and non-repairing:

- an empty or absent bundle path is populated once;
- an existing bundle is only ever validated against its expected file set,
  permissions, and version — never repaired or supplemented;
- a validation mismatch fails startup instead of being fixed silently.

This makes a retained-volume mismatch (for example, a volume left over from
an incompatible earlier version) visible as a startup failure instead of a
silent credential change.

### Database Credential Separation

Database access is split by purpose into separate credential files, never
passed as plain environment variables. Services consume credentials through
`*_URL_FILE`/`*_FILE` path environment variables pointing at the
bootstrapped volume, not through inline secret values. PostgreSQL mounts only
provisioning state, `db-bootstrap` mounts both, and storage services,
`setup-web`, and `app` mount runtime state only. The last two services cannot
read provisioning or operator credentials.

| credential | purpose |
| --- | --- |
| Provisioning | Schema migration, capability-login provisioning. |
| Operator | Non-owner capability login for setup claim, migration control state, and operator password reset. |
| Runtime | The sole credential the long-running application process ever holds. |

### Media Transform Boundary

Production `app` and `media-transform` share a dedicated internal network.
Only `app` also joins the default backend network; `media-transform` has no
database or storage route, credential environment, secret/state mount, or
published port. The transform process handles bounded image/audio requests and
does not start the application lifecycle. The two containers share the host
kernel, so this boundary limits credentials and network access but is not a
complete sandbox.

## Services And Volumes

Checked against `containers/dev/compose.yaml` and `containers/prod/compose.yaml`
by `lint:repo:container-inventory`. `-` means the deployment does not run
that service or own that volume. Role colors match the diagram above: 🔵
bootstrap, 🟢 data store, 🟡 one-shot provisioning, 🔴 externally-facing, ⚪
dev-only tooling (not a bootstrapped or provisioned dependency).

### Services

<!-- container-inventory: services -->

| | role | dev service | prod service |
| --- | --- | --- | --- |
| 🔵 | Materializes the secret bundle and database URL files. | `secret-bootstrap` | `secret-bootstrap` |
| ⚪ | Development toolchain container: repo checkout, editors/agents, and all `task` entrypoints. | `dev` | - |
| 🟢 | Database data store. | `db` | `db` |
| 🟡 | Restores the runtime write-epoch token of a retained database from legacy state when it matches. | `runtime-epoch-recovery` | `runtime-epoch-recovery` |
| 🟡 | Initializes an empty database or verifies an existing one, then provisions capability logins. | `db-bootstrap` | `db-bootstrap` |
| 🟢 | Object storage cluster coordinator. | `seaweedfs-master` | `seaweedfs-master` |
| 🟢 | Object storage volume server. | `seaweedfs-volume` | `seaweedfs-volume` |
| 🟢 | Object storage filer (file/directory metadata). | `seaweedfs-filer` | `seaweedfs-filer` |
| 🟢 | Object storage S3-compatible API gateway. | `seaweedfs-s3` | `seaweedfs-s3` |
| 🟡 | Provisions the storage bucket and lifecycle rule. | `seaweedfs-s3-init` | `seaweedfs-s3-init` |
| 🟡 | Serves administrator setup and completes deployment setup. | - | `setup-web` |
| 🔴 | Routes requests to setup or the running application by deployment phase. | - | `phase-gateway` |
| 🔴 | The long-running application process. | - | `app` |
| 🔒 | Parses and transforms uploaded or imported image and audio bytes without database or storage credentials. | - | `media-transform` |

### Volumes

<!-- container-inventory: volumes -->

| | role | dev volume | prod volume |
| --- | --- | --- | --- |
| 🔵 | Provisioning bundle and provisioning/operator URL files. | `filomesa-provisioning-state` | `filomesa-provisioning-state` |
| 🔵 | Runtime bundle and runtime URL file. | `filomesa-runtime-state` | `filomesa-runtime-state` |
| 🔵 | Read-only legacy shared deployment state, used only to recover the runtime write-epoch token. | `filomesa-legacy-deployment-state` | `filomesa-legacy-deployment-state` |
| ⚪ | Dev container home directory (editor/agent/tool state). | `filomesa-home` | - |
| 🟢 | Database data directory. | `filomesa-postgres-19-data` | `filomesa-postgres-data` |
| 🟢 | Object storage cluster coordinator state. | `filomesa-seaweedfs-master` | `filomesa-seaweedfs-master-data` |
| 🟢 | Object storage volume server data. | `filomesa-seaweedfs-volume` | `filomesa-seaweedfs-volume-data` |
| 🟢 | Object storage filer metadata. | `filomesa-seaweedfs-filer` | `filomesa-seaweedfs-filer-data` |
| 🟢 | Object storage S3 gateway scratch space. | `filomesa-seaweedfs-s3-scratch` | `filomesa-seaweedfs-s3-scratch` |
