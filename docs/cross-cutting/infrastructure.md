# Cross-Cutting / Infrastructure Requirements

This document records the infrastructure contract required to run the system.
Executable values live in deployment configuration, environment files, and code.

## Configuration Ownership

- Bootstrap values are required before database-backed configuration can be
  loaded.
- Runtime environment values are deployment-owned and take effect after restart.
- Database-owned system configuration is normally operator-managed through
  authenticated admin surfaces. The append-only
  `db server-config add-origin` command is the direct provisioning-URL path for
  adding a public HTTPS origin; the other direct `db server-config` commands
  remain recovery operations.
- Compose/service variables configure the service that consumes them; do not
  inject an entire deployment `.env` into application containers.
- Database URLs are split by responsibility. Provisioning and migration use an
  owner-only provisioning URL, setup claim uses a separate operator-capability
  URL, and the server receives only a runtime login URL that can bind the
  runtime capability role.
- Deployment credentials may be delivered through typed `*_FILE` inputs. These
  files must be regular owner-only files containing one value. The advanced
  external S3 path accepts an owner-only TOML file for non-secret settings and
  separate secret files; without static credentials, the storage adapter uses
  the SDK credential chain.
- `.env` is not the standard configuration source. The standard deployment
  path requires no operator-supplied environment variable; every current
  `containers/prod` environment and Compose variable is classified by source,
  owner, and standard-path requirement in
  `config/settings/source_inventory.json`, checked by
  `lint:contracts:configuration-source-inventory` against the literal
  variable surface in the canonical production Compose files. Advanced/operator inputs are reached
  through CLI options or an operator config file, never through a `.env` copy
  duplicating Compose defaults. See
  [Configuration](../backend/architecture/configuration.md#configuration-source-boundary)
  for the closed source vocabulary.

## Startup And Recovery Ownership

Startup admission checks each owner through its normal read path. A failed
check produces safe operator guidance, but startup does not repair the owner as
a side effect. The read-only `server diagnose` surface can combine these
checks; it does not claim complete serving readiness and does not run recovery
sweeps, migrations, artifact repair, cutover, bucket creation, or provider
default creation.

- **Configuration** owns bootstrap environment validation and the validation of
  database-owned settings. Operators correct invalid values through the
  appropriate deployment or authenticated administration surface, then retry
  startup. Configuration checks do not print secret values.
- **Database** owns connectivity, revision, schema, permission, and runtime
  write-epoch readiness. The server uses the runtime URL and runtime login for
  admission. Provisioning URL commands own initialization, migration, artifact
  repair, runtime-login provisioning, and cutover; those operations require
  their documented authority and quiescence or production conditions.
- **Storage** owns object-storage reachability and configuration. Bucket
  creation and lifecycle policy belong to provisioning or the external storage
  operator, not to a failed server start. A storage failure is repaired at that
  owner and startup is retried.
- **Provider configuration** owns validation of persisted provider settings.
  Provider accounts and credentials remain deployment/operator-owned. The
  application may start with no active provider; provider-backed operations
  then report `NO_ACTIVE_PROVIDER` until an operator configures one. When no
  persisted provider exists, normal startup leaves the provider registry empty.
  Startup does not create provider configuration, create provider accounts, or
  silently select a replacement. Read-only diagnosis can report the missing
  active provider but does not create provider configuration or select a
  provider.
- **Mandatory recovery** owns its startup wiring and recovery sweep. The normal
  lifecycle runs the sweep before successful admission, while diagnosis checks
  only that the recovery composition is callable. Recovery failures are
  reported separately from optional maintenance degradation.

`/health` is liveness-only. Use the owner-specific operator commands or
`server diagnose` to investigate a startup report, and follow the report's
conditions before applying any recovery action. No startup path may use a
provisioning credential as the long-running application credential.
The normal application exposes `/ready` separately: it returns a fixed body
with `200` only after startup admission succeeds and `503` otherwise, with
`Cache-Control: no-store`. Setup completion is read from durable installation
state, never inferred from active-admin existence.

The deployment secret bundles are generated only for empty bundle directories.
An existing complete bundle is verified without regeneration; partial, unknown,
version-mismatched, or permission-insecure bundles fail closed. Bootstrap
maintains separate provisioning and runtime bundles at version 2. Their closed
file sets are the source of truth for secret ownership. Production Compose
stores provisioning credentials and provisioning/operator URL files in
`filomesa-provisioning-state`, and runtime credentials and the runtime URL in
`filomesa-runtime-state`. `secret-bootstrap` writes both. PostgreSQL reads only
the provisioning volume; `db-bootstrap` reads both; `seaweedfs-s3`,
`seaweedfs-s3-init`, `setup-web`, and `app` read only the runtime volume. The
application and setup server therefore cannot read provisioning credentials.
Backups must capture both state volumes, PostgreSQL data, and bundled
object-storage data as one consistent deployment set. Restoring only a subset
can leave database credentials or media references mismatched. If either
bundle is lost or inconsistent, bootstrap will not regenerate or repair it.
Recover the matching state from the backup or create a separate disposable
deployment and reinitialize it. Compose does not create or validate backups,
and successful automatic recovery is not guaranteed. The operator command
never prints secret values. Existing production deployments must be recreated
from a fresh database and both new state volumes; the former shared volume is
not migrated or read by the new bootstrap. Production Compose named volumes use the
`filomesa-` prefix, while PostgreSQL and the SeaweedFS data roles keep
their own durable volumes. The SeaweedFS S3 gateway is stateless; its
image-declared `/data` path is explicitly mounted on the named
`filomesa-seaweedfs-s3-scratch` volume so the image does not create an opaque
anonymous volume. The scratch volume is not the source of persisted objects.

## Required Dependencies

The application requires:

- PostgreSQL for users, sessions, messages, workflows, provider configuration,
  system settings, and execution history;
- S3-compatible object storage for media binaries and provider-fetched files;
- at least one configured LLM provider before chat requests can complete.

Media binaries are not stored in PostgreSQL. Object storage must provide a
lifecycle safety net for abandoned pending uploads; see [Storage](storage.md).

## Port Ownership

Ports are owned by the service/configuration that binds them. Documentation may
describe intent, but code, Compose files, and environment examples are the
executable source of truth. When changing a port, update the owner and any tests
or docs that describe the public contract.

## Production Container Deployment

The production Compose service graph, credential flow, setup-to-app handoff,
storage modes, and image ownership are owned by the
[production container contract](container/prod.md#deployment-contract).
User-facing deployment, maintenance, and retained-database recovery steps are
in the FiloMesa website's user guides; users do not need this infrastructure
overview to follow those procedures.

## Optional Dependencies

Reverse proxies, HTTPS termination, external object storage, and workflow preset
directories are deployment choices. They must preserve the same application
contracts: secure auth transport, reachable storage, validated provider config,
and explicit ownership of runtime settings.

## Static Asset Caching

Static HTML documents require revalidation on each reuse so deployments can
deliver the current entry document. Vite assets with content hashes in their
filenames may be cached as immutable for one year. Fixed-name static files use
a one-day freshness period. These policies are sent on both successful file
responses and conditional `304 Not Modified` responses. Gzip compression stays
enabled for eligible responses at the existing 1,000-byte minimum.

## Application-Managed State

The application owns database schema/versioning through its provisioning and
migration CLI rather than at server startup (see
[Database Baseline](../backend/architecture/database_baseline.md)), default system config
initialization, media lifecycle bookkeeping, and in-process maintenance jobs. It
does not manage external bucket lifecycle policy, provider accounts, TLS
certificates, or deployment secrets. Provider choice is request-time state:
the selected model identifies its provider, while an unset user model remains
unset. Runtime database login provisioning is an operator action exposed through
the CLI/task surface so server startup does not need provisioning authority.

## Setup Server Boundary

The setup-only server (`filomesa setup server`) is a separate application
composition, not a mode of the normal server. It connects with the same
runtime-only database credential as the normal app, never a provisioning or
operator URL, and exposes only setup status, setup completion, static setup
assets, and liveness -- no admin, auth, chat, or provider routes. It performs
no schema migration, artifact repair, bucket management, or epoch rotation.
On successful completion it signals its own graceful shutdown after the
success response is sent; a resend after completion is rejected as a normal
already-used-claim error, not a special-cased retry path. See
[Auth](auth.md) for the setup claim authority it consumes.

Setup completion validates the issued claim token's 22-character URL-safe
encoding at the request boundary. The runtime database checks claim generation,
status, database-clock expiry, failed-attempt limit, and digest before password
hashing; a digest mismatch is recorded in that transaction. Password hashing
runs only after admission commits. The completion entrypoint repeats the same
claim checks while atomically consuming the claim and creating the first admin,
so expiry or a competing request during hashing cannot authorize completion.
