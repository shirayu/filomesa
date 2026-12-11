# Cross-Cutting / CLI

The CLI is an operator/developer interface to the same application contracts used
by the server. It should not maintain a separate business model.

## Command Model

CLI commands either call the running server through authenticated APIs or perform
explicit local/recovery operations. Commands that bypass the server must document
why server access is unavailable or inappropriate.

## Local State

CLI local state stores only client-side convenience data, such as selected
server profile or current authenticated session metadata. It is not the source
of truth for users, provider settings, workflows, or system configuration.

Never store raw secrets unless the command is explicitly a local credential
manager and the storage mechanism is approved.

## Runtime Configuration

Server runtime configuration should normally be changed through authenticated
admin APIs. Direct database recovery commands exist for cases where bad
database-owned config prevents normal startup; they are administrative escape
hatches and should preserve validation.

`db server-config add-origin <https-origin>` adds one public origin to
`cors.origins`, validates and canonicalizes it, preserves existing origins, and
is idempotent. Run it after `system_config` exists with the owner-only
provisioning URL; runtime and setup-claim operator URLs are not valid inputs.

`server start` treats every application startup failure as a process failure. In
`--reload` mode, the reload parent owns this handoff: it waits for the worker to
reach serving readiness and exits non-zero when the worker fails before that
point. The worker remains the owner of startup checks and remediation details;
the parent only transports the worker lifecycle result and does not reimplement
database or schema policy.

Standard start renders the primary safe startup report after the lifecycle
closes. Reload workers log the same report fields and the parent reports only
that the worker did not become ready. Neither path prints raw exception text,
credentials, SQL, or secret-bearing URL content. This keeps the failure cause
and its remediation owned by the check that detected it.
The owning process also records source frames in the structured
`startup_traceback` log field for startup exceptions. The field deliberately
omits exception messages and locals, so it cannot expose credentials, SQL, or
secret-bearing URL content.

`server diagnose` is the read-only operator surface for the same startup
prerequisites. It uses the runtime database URL and runtime login, checks all
owner probes in order, and returns failure only when a report is fatal. The
`task diagnose` wrapper is equivalent. Diagnosis does not run startup recovery,
maintenance, migration, artifact repair, cutover, bucket creation, or provider
configuration/model selection, and it is not a replacement for `/health`, which
remains liveness-only.

The remote `server-config` command may use an internal authenticated
whole-configuration endpoint so operators can apply scripted or bulk changes
without exposing that full-replacement contract to browser admin settings. The
browser admin UI must use region-scoped update commands and must not depend on
the CLI whole-configuration shape.

The top-level `server-config set` command is the normal
operator path for changing individual settings. It calls a running server, so run `auth login --server <url>`
with an API key (created in the web UI) first. `db server-config` edits the
database directly and is only for recovery when the server cannot start.

## Authentication Flow

The CLI authenticates with an API key. `auth login` reads it from
`FILOMESA_CLI_API_KEY` when set, or prompts with echo disabled otherwise. It
does not accept an API key as a command-line argument. When saving a key for a
non-loopback `http://` server, the CLI warns that the connection is unencrypted;
use HTTPS for remote servers. Loopback HTTP remains available for local use.

The CLI supports API-key listing and deactivation. Create keys in the web UI,
which requires a browser session.

## Database URL Behavior

Commands that need database access must make the selected database URL clear and
avoid silently mixing environment, profile, and explicit URL sources.

`db provision`, provisioning health checks, runtime-login provisioning, retained
database migration operations, and cutover are operator commands:
they run with the provisioning database URL, not the server runtime URL.
`setup claim --database-url-file` consumes the operator URL, while
`db provision --database-url-file` and
`--runtime-write-epoch-token-file` are the file-based form used by production Compose.
The optional `--verify-existing` flag performs only current-head, schema, and
installation readback; it never initializes, migrates, or repairs. Compose
bootstrap uses `--initialize-if-empty`: it provisions only a truly empty
database and otherwise verifies the retained database. A failed verification
reports the detected revision, schema, or installation-state issue and stops
without retrying fresh initialization.
`db runtime-permissions` is deliberately different: it must use the runtime
login so that inherited capability grants are tested as the server sees them.
Repository task wrappers set
`FILOMESA_DATABASE_URL` to `FILOMESA_DATABASE_PROVISIONING_URL` for commands
whose CLI shape reads the database URL from the environment.
`db provision-runtime-login` creates or verifies a non-owner runtime login from
an owner-only provisioning URL file and deployment secret bundle. It prints
only secret-free success information; it never accepts or emits a credential
URL. The application runtime URL is assembled by the deployment wiring.
`db provision-capability-logins` creates or verifies both the runtime login and
the separate non-owner operator login. It takes the owner-only provisioning URL,
operator URL, and secret bundle paths used by production Compose. The operator
URL is consumed by `setup claim`, which therefore runs as the operator
capability identity rather than the database owner.
`db runtime-permissions` checks schema usage and table privileges for the runtime
login. It rejects missing DML grants on application tables, any DML grant on
runtime control tables, and mutation access to `alembic_version`.
`db runtime-write-health` compares the active database epoch with
`FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN` and prints only secret-free identity and
remediation data. The server performs the same readiness comparison during
normal startup with its runtime database URL; the CLI command is for operators
to diagnose and confirm repairs.

`bootstrap secrets <directory> --scope {provisioning,runtime}` creates or
verifies one scoped deployment secret bundle. It succeeds for an empty
directory or an unchanged complete bundle and refuses to repair partial,
unknown, mismatched, or insecure entries. Secret values are not printed by this
command.
The production Compose one-shot uses
`bootstrap compose-secrets --provisioning-bundle <dir> --runtime-bundle <dir>
--provisioning-database-root <dir> --runtime-database-root <dir>` to validate
both bundles and derive purpose-specific database URL files in separate
volumes. Production runtime services read only runtime files; `db-bootstrap`
also reads provisioning files for database setup.
`bootstrap runtime-epoch` restores the runtime write-epoch token of a retained
database from the legacy deployment-state volume only when its digest matches the
active database epoch; otherwise it fails closed without changing state.

`storage provision` is the one-shot provisioning boundary for bundled
S3-compatible storage. It uses the environment-owned storage settings, creates
the media bucket when needed, applies the pending-media lifecycle policy, and
verifies the resulting rule. Bundled Compose runs it in a separate completed
service before setup or the application; the external-S3 overlay leaves bucket
and lifecycle ownership with the external storage operator.

`storage write-health` is a separate explicit diagnostic. It tests object
write and delete permissions with the runtime storage settings, including the
same storage config file and environment precedence, and does not create the
bucket or require database configuration. If deletion fails, the command
reports the reserved probe key for manual removal. `task storage:write-health`
is a convenience wrapper around the CLI command.

These URL and role boundaries are intentional and non-interchangeable:
`server diagnose` and normal startup exercise the runtime login through
`FILOMESA_DATABASE_URL`. The repository wrappers for `db:check:database`,
`db:check:runtime-write`, migration, artifact-repair, login-provisioning, and
cutover use the provisioning authority through
`FILOMESA_DATABASE_PROVISIONING_URL`. `db:check:runtime-permissions`
intentionally uses `FILOMESA_DATABASE_URL` to check the runtime login's
permission contract. A successful provisioning check does not prove that the
runtime login, runtime permissions, or runtime write epoch is ready.

The repository `task db:check` wrapper runs all read-only diagnostics in order:
`db:check:database` checks connectivity, admin access, migration head, and
schema, `db:check:runtime-write` checks runtime write epoch readiness, and
`db:check:runtime-permissions` checks the runtime login's permission contract.
The aggregate intentionally combines provisioning-role checks with the
runtime-role permission check. All leaves are attempted even when one fails,
and the wrapper exits non-zero if any diagnostic fails. The aggregate accepts
no arguments.

The retired baseline adoption commands are intentionally absent. An unversioned
retained database must be recreated or handled by an explicitly owned migration
or cutover procedure; runtime admission never stamps it implicitly.

`db migrate plan` reads the known current revision and displays the sole path to
head. `db migrate apply --confirm-quiesced` confirms that application traffic
and background writers have already stopped, then applies that path atomically
with the provisioning owner. Quiesced describes deployment writer state; it is
not Alembic's offline SQL mode, which this surface does not provide. The CLI has
no downgrade command. Before commit, failures roll back revision, schema, and
data together; after commit, restore the confirmed backup or ship a reviewed
forward revision. Applying a migration does not rerun the mutable current
artifact installer.
Both `db migrate plan` and `db migrate apply` accept the same explicit database
URL sources as `db provision`: a positional URL or `--database-url-file`. If
neither is given, they fall back to the existing `FILOMESA_DATABASE_URL`,
`FILOMESA_DATABASE_URL_FILE`, and operator config resolution, so the
`task db:upgrade` wrapper contract is unchanged.

A retained database older than the repository head is outside the supported
data-conversion contract. `db migrate` advances schema revisions only; it takes
no extra data-conversion inputs, and it does not rewrite
persisted setting payloads. After a successful commit, run `task db:check`,
`task diagnose`, and startup with the runtime URL. Do not use Alembic downgrade
for recovery; restore the confirmed backup or use a reviewed forward fix.

`db repair-artifacts --confirm-quiesced` is the explicit retained-database
workflow for current grants, roles, functions, and triggers when the Alembic
revision is already the repository head. It requires the provisioning owner,
the same writer-quiescence confirmation, and a transaction-scoped migration
lock. The command verifies the full current target before commit. It is not a
schema upgrade and must not be run while application or background writers are
active.

The repository wrappers expose the basic subcommands while supplying `FILOMESA_DATABASE_PROVISIONING_URL`
to the CLI:

```bash
task db:upgrade -- plan
task db:upgrade -- apply --confirm-quiesced
task db:repair:artifacts -- --confirm-quiesced
```

The direct executable forms use the same arguments after `filomesa db`. The
read-only `check` and `plan` commands do not imply permission to mutate, and the
confirmation flags are accepted only by their matching mutation commands.
`task dev:db:revision -- -m "<review summary>"` is a developer-only repository
mutation: it creates an autogenerate candidate for review and is not an operator
database upgrade command.

`db cutover` is the operator boundary for destructive runtime cutovers.
`create` records a planned identity set. `advance` accepts only the closed
command vocabulary and delegates preflight consumption, generation CAS,
forward-fix accounting, and successor creation to application use cases. It
prints the resulting ledger record as JSON and never edits rows directly.
Use it when a production runtime handoff must preserve existing durable state
while rotating the active write epoch, migrating protected runtime data, or
opening traffic to a release that is forward-only after admission. Do not use it
for fresh database initialization, old schema upgrade, disposable development
database repair, or routine startup readiness checks.

The command shape is intentionally small. Operators first create one planned
ledger record, then advance that record one legal transition at a time:

```bash
db cutover create \
  --environment <environment-identity> \
  --deployment <deployment-identity> \
  --migration <migration-identity> \
  --schema <schema-identity> \
  --release <release-identity> \
  --proof-json '{"ticket":"change-id"}'

db cutover advance <cutover-id> <transition> --proof-json '{"ticket":"change-id"}'
```

`<transition>` is one of the generated `CutoverCommand` values, not free-form
operator text. Most transitions need only proof JSON. Guarded transitions add
the specific evidence they consume: backup and preflight transitions use
`--backup-identity`, `--preflight-nonce`, and `--artifact-digest`; traffic
transitions use `--gateway-generation`, `--close-intent-id`, or
`--readback-proof`; forward fixes use `--forward-fix-release`; successor
cutovers require all successor identity flags together.

The `migrate` transition is the only transition that activates a new runtime
write epoch. It requires `--epoch-release` and `--epoch-generation`, and the raw
epoch token must come from `FILOMESA_CUTOVER_EPOCH_TOKEN` or the interactive
prompt. The token must not be passed as a command-line flag or embedded in
`--proof-json`; the command derives non-secret epoch material before calling the
use case.
The stable operation boundary is documented in
[Runtime Write Epoch](durable-settlement-runtime/runtime-write-epoch.md) and
[Runtime Cutover](durable-settlement-runtime/runtime-cutover.md).

## Chat And Model Commands

CLI chat/model behavior should use the same provider, session, message, and
error contracts as the server. Do not add CLI-only request shapes unless the
backend contract intentionally changes.

The CLI-local `default_model` is convenience state, not a provider default. Its
canonical value is the qualified `provider_id/provider_model_id` wire value;
local aliases may point to that value but do not select a provider implicitly.
A bare value is accepted only when exactly one provider is Active: the server
qualifies it with that provider and then checks that the provider has the
model. A missing value must
return `MODEL_SELECTION_REQUIRED`, and chat commands must not fall back to the
current, first, or another provider's model. Provider and model failures use the
generated error contract shared with the server.

When the CLI mutates an existing persisted chat session, it must carry the
session revision returned by load/save responses and send it as the expected
revision. CLI resume/import flows must not rely on a missing-revision fallback
that can turn an existing-session update into a create-like path.

## Runtime Contract Version Mismatch

The CLI sends `X-Runtime-Contract-Version` on every request. If the server
rejects the version on a fenced runtime endpoint, the CLI must not retry with
a guessed older shape or silently degrade: the mismatch surfaces as an
`AppException` carrying the server's expected version identity, the command
prints an upgrade-required message naming that expected version, and the
process exits non-zero. There is no compatibility conversion for old request
shapes; operators must upgrade the CLI.
See [Runtime Contract Version](durable-settlement-runtime/runtime-contract-version.md)
for the shared frontend and CLI upgrade handoff.

The CLI parser keeps command names, arguments, and help text available without
constructing the server application or loading its router registry and ORM
models. Runtime dependencies for server startup, diagnosis, schema generation,
and operator database commands are imported only when their command executes.
This keeps help and parser-only uses independent of application startup wiring.
