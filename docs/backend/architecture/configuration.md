# Backend / Architecture / Configuration

Configuration is split by ownership. The important rule is not where a setting
happens to be read today, but who is allowed to change it and when the change is
expected to take effect.

## Ownership Model

| class | owner | examples and rules |
| --- | --- | --- |
| Bootstrap environment values | deployment/runtime bootstrap | Needed before the application can read database-backed configuration. Database URL is the primary example. |
| Runtime environment values | deployment configuration | Deployment inputs resolved at process start and changed through deployment configuration. |
| Database-owned system configuration | authenticated admin surfaces and recovery CLI paths | Operator-managed runtime policy mapped into domain configuration models before use. |
| Presentation constants | presentation layer | Route names and similar UI/API presentation details. Domain must not import them. |
| Technical adapter constants | infrastructure adapters | Provider, database, storage, and library integration details. Domain must not import them. |

## Log Level

The log level is database-owned system configuration, applied at server start
and again when system configuration is applied at runtime. `FILOMESA_LOG_LEVEL_OVERRIDE` is an
operator escape hatch that takes precedence over the stored level at each of
those points, so diagnostics can be raised or lowered for a deployment without
editing stored configuration. An unrecognized level name falls back to `INFO`.
What may appear in logs is governed by the Logging section of
[Security](../../cross-cutting/security.md#logging).

## Runtime Contract

Configuration enters the system as untrusted strings and is validated into
Pydantic models before it crosses into application code. Consumers should depend
on typed settings or focused services, not environment variables.

Browser auth uses split ownership: `access_session_expire_seconds` is
database-owned system configuration, while `refresh_token_hash_pepper` and
`auth_session_token_hash_pepper` are runtime environment secrets. Pepper values
must be available before token services are constructed and should not be
exposed through admin settings responses.

Use cases should receive dependencies through DI and the unit of work. Direct
settings injection is acceptable for stateless policy values, but repository
access and cross-repository consistency still belong behind
`UnitOfWorkInterface`.

Database-owned settings must be converted back into domain aggregates/value
objects before leaving infrastructure. This prevents SQLAlchemy models, JSON
blob details, and migration concerns from leaking inward.

`config/settings/management_access.json` is a hand-authored policy artifact,
not a runtime settings source. It records each setting's owner, access surface,
principal, actions, value exposure, and source evidence. The inventory covers
`SystemConfig`, `EnvironmentSettings`, `DatabaseBootstrapSettings`, and
individual Provider records. `lint:contracts:configuration-management` keeps
its paths closed over the typed models and CRUD request contracts, checks that
admin API writes exist in their request models, and rejects stale evidence
paths. New configuration fields must update the model and inventory together.

Database-owned operator settings are editable in the authenticated Web UI by
default. A setting kept outside that path needs a concrete security or
operational reason in the inventory. Deployment, bootstrap, and secret-file
inputs remain owned by their respective operator surfaces; user preferences,
derived runtime state, and readback are outside this ledger. The ledger records
implemented access paths, not planned UI work.

For database-owned settings, successful writes become available to consumers
after persistence according to the consumer's operation boundary. A consumer
that captured a snapshot keeps it for the active operation. `apply` on an
access entry records a path-specific exception to that rule. Provider record
updates commit first and replace the runtime registry before the API reports
success, so new requests use the updated Provider while active streams keep
their original Provider instance. This does not require a process restart.

## Maintenance Settings Boundary

Maintenance scheduler controls remain deployment-owned environment settings and
are exposed as read-only values in the admin information page. The execution
limits for maintenance jobs are database-owned `SystemConfig.maintenance`
values. The Admin Maintenance Settings page edits those execution limits through their
dedicated API contract; it does not send scheduler controls or the
deployment-owned worker-pool limits.

Maintenance execution settings are read from database-backed configuration.
The runtime does not read execution limits from environment variables or
environment configuration.

Each maintenance job snapshots its narrow execution value object once at the
start of `run`. A single run therefore uses one coherent limit set even when an
administrator updates settings concurrently; the next run observes the new
snapshot. A successful persistence followed by runtime validation replaces the
active execution settings. Persistence failures and invalid runtime settings
leave the active process state unchanged.

Whole-account export policy follows the same ownership split: retention and
archive-size limits are database-owned export settings edited by administrators
and snapshotted when a job is admitted, while heartbeat/stale detection and
maintenance scheduling remain runtime controls. Runtime controls govern worker
health and housekeeping; they do not rewrite an existing job's retention or
archive-size contract. The durable export lifecycle and recovery boundary are
documented in [Export Jobs](export-jobs.md).

The chat streaming abort-persistence timeout follows the same database-owned
boundary through `SystemConfig.chat_streaming`. The dedicated admin update
persists the value before replacing the request-visible runtime snapshot, so
new chat requests use the new value while an already-constructed chat use case
keeps its original timeout. Missing values use the database default. A persistence or runtime-apply failure leaves the active
process state unchanged, while a successfully persisted value is applied on a
later startup if the current process cannot apply it.

## Configuration Source Boundary

`management_access.json` tracks who may change a setting once it exists. A
separate hand-authored inventory, `config/settings/source_inventory.json`, tracks where
each deployment-facing input currently comes from and what happens to it
across a restart or an empty volume. Every variable is closed over one of these
sources:

| source | meaning |
| --- | --- |
| `fixed_default` | A safe built-in default; overriding it is an advanced/operator input, not required on the standard path. |
| `generated_secret_or_config_file` | A secret generated once and persisted (bootstrap peppers, epoch token, storage/database credentials). |
| `cli_or_operator_config_file` | An operator-only input reached through a CLI command or an operator config file, not required on the standard path (for example the database provisioning URL). |
| `compose_internal_wiring` | A value Compose forwards between its own services. The production deployment uses this source only for project-local file paths and service endpoints, never secret values. |
| `db_owned_web_ui` | An application setting stored in the database and editable through the authenticated Web UI/API after startup. |

`lint:contracts:configuration-source-inventory` keeps this inventory closed
over the variable-name surface actually present in the canonical
`containers/prod/compose.yaml` and
its advanced overrides, extracted independently of the inventory itself. The standard
deployment path never requires an operator-supplied environment variable or
a copied `.env` file; entries marked `required_on_standard_path: true` are
satisfied by fixed defaults or generated secrets instead. `DatabaseBootstrapSettings`
additionally accepts an advanced-path operator TOML config file (path named by
`FILOMESA_BOOTSTRAP_CONFIG_FILE`) as an alternative to the environment
variable; a missing file is not an error, and an existing file that is
group/world-readable, malformed, or has an unknown key fails closed instead of
being silently ignored.

## Apply State

Settings responses may expose both configured values and active process values.
The backend owns the comparison between them because it knows the composition
rules, restart semantics, and display grouping. Frontend code should consume
generated `*_apply_state` fields and generated `SettingApplyState` values
instead of recomputing pending state from raw value comparisons.

Media settings are the main runtime-apply contract; other display groups, such
as message text, expose their own `*_apply_state` field. The configured values
are the database-owned policy that admin forms edit. The active values describe
the current process behavior for the same display group. Media update handling
persists the configured values and attempts to apply the corresponding runtime
settings for new requests immediately. When that runtime application succeeds,
configured and active values converge in the response.

`pending_restart` means the backend has detected active/configured drift for
the display group. That can happen after a failed runtime apply, a recovery path
that persisted configuration without updating the current process, or another
process with different active state. The frontend displays the generated
apply-state field and active values as group status; it must not infer pending
state by comparing individual configured and active fields.

Apply-state fields are grouped by the user-visible setting area they describe,
not by database table or internal model field. Add a new
`<group>_apply_state` field when a new displayed settings group has independent
restart/apply semantics; do not collapse distinct groups into a single boolean
unless the UI and backend contract truly share one state.

Chat export and import limits are database-owned. The database is the sole
source of truth; runtime startup does not
import values from `FILOMESA_EXPORT__*`. Admin updates replace all export limit
fields together and apply to the current process without a restart.

All export/import limit fields are strictly positive; zero is not an implicit
disable sentinel. Persisted settings are validated as stored, so invalid legacy
rows fail typed reads and require explicit operator correction.

## Dependency Injection

DI exists to make ownership explicit:

| dependency kind | construction rule |
| --- | --- |
| Heavy objects such as engines, HTTP clients, schedulers, and storage/provider clients | Created at lifecycle boundaries and reused. |
| Lightweight use cases and services | Constructed with explicit dependencies. |
| Presentation wiring | Wires dependencies without importing infrastructure details into domain or use-case modules. |

When adding a dependency, choose the narrowest interface that expresses the
consumer's responsibility. Avoid passing application-wide containers or raw
settings objects into code that only needs one policy value.

## Database And Provisioning Boundary

The infrastructure data layer owns SQLAlchemy models, engine/session lifecycle,
and schema initialization. Domain owns the meaning of persisted data.

Database provisioning creates the current baseline described in
[Database Baseline](database_baseline.md). Do not encode persistent
compatibility behavior only in ad-hoc startup code.

## External Library Boundary

External libraries are integrated directly in infrastructure adapters when they
are the simplest stable boundary. Adapter code must translate library-specific
types, errors, streaming semantics, and configuration quirks into domain/use-case
contracts before returning.

Provider-specific behavior belongs in provider adapters. Database-specific
behavior belongs in repositories/provisioning artifacts. Presentation-specific behavior
belongs in route and schema code.
