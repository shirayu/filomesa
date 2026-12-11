# Inspect the setup screen only

To inspect the setup form visually inside the development container, use the
Vite development server with its temporary in-memory setup API mock. This does
not require a database, a claim, or the normal application:

```bash
task dev:fake-setup-screen FAKE_SETUP_SCREEN_PORT=25072
```

Open <http://127.0.0.1:25072/setup.html> on the host. This is the dedicated
setup-screen URL; `/` and `/login` remain the normal frontend routes. Vite
serves the setup page with hot reload, while the mock returns a pending
installation status so the form is displayed. It does not issue claims, create
users, validate credentials, or persist submitted values. Use dummy values and
stop it with `Ctrl-C` when finished. The selected port must be published by
[`../compose.yaml`](../compose.yaml) on the host.

To inspect the unavailable-service screen added for deployment failures, start
the same server in unavailable mode:

```bash
FAKE_SETUP_SCREEN_MODE=unavailable \
  task dev:fake-setup-screen FAKE_SETUP_SCREEN_PORT=25072
```

Open <http://127.0.0.1:25072/setup.html>. The page should show
Deployment needs attention, a refresh button, the service-status command, the
recent-log command, and separate instructions for a first installation versus
an already completed installation. The fake mode only makes GET /setup/status
return HTTP 503; it does not start or stop real services. To return to the
normal setup form, stop the task and run the command above without
FAKE_SETUP_SCREEN_MODE=unavailable.

Repair the owner named by the report before retrying startup. Database
initialization, migration, artifact repair, and runtime-login provisioning use
the provisioning URL and remain separate from the runtime URL. Storage bucket
creation and lifecycle rules belong to the Compose storage initializer, while
provider settings are corrected through their configuration owner. Normal
startup may bootstrap a default provider configuration from runtime settings
when no persisted configuration exists; it does not modify existing provider
configuration or create provider accounts. `task diagnose` does not create a
bucket, provider configuration/default, or recovery state.

`FILOMESA_DATABASE_PROVISIONING_URL` is the owner/provisioning credential for
database lifecycle operator tasks, including retained database adoption and
schema migration. Task wrappers select it for provisioning mutations and
database/runtime-write diagnostics. The runtime-permissions diagnostic and
backend startup use `FILOMESA_DATABASE_URL`, which is runtime-only. The
administrator bootstrap uses the separate owner-only operator URL file for
claim issuance and the runtime URL file for setup completion; it never uses
the provisioning owner login for either capability operation.
The default dev runtime login is `filomesa_runtime_app`; the Compose bootstrap
provisions its capability roles before `task db:setup:dev` runs. Host-side
operator tools can use the provisioning
URL with `localhost:${FILOMESA_POSTGRES_PORT:-25432}` instead of `db:5432`.

When the PostgreSQL volume is retained but the runtime state volume was
recreated, the `runtime-epoch-recovery` one-shot restores the token from the old
`dev-filomesa_filomesa-deployment-state` volume if it matches the database; it
fails closed otherwise and the database data is left intact. Restore the old
state or a backup first.

If `task db:check:runtime-write` still reports a missing or mismatched active epoch
on a disposable development environment whose data may be discarded, recreate the paired
`filomesa-provisioning-state`, `filomesa-runtime-state`, and PostgreSQL volumes so Compose generates a new
bundle and database together. Do not copy this repair shortcut into production;
production token changes use the ordered cutover workflow.

The SeaweedFS S3 API is available at `http://seaweedfs-s3:8333` (inside the
compose network) or `http://localhost:29000` (from the host). Development-only
storage credentials are generated in the deployment-state volume.

If you already have a PostgreSQL volume created by the former host `.env`
flow, recreate the disposable PostgreSQL and deployment-state volumes before
starting Compose. The new database password is generated and retained in the
deployment-state volume.

`seaweedfs-s3-init` creates the media bucket and applies the pending media lifecycle rule. Objects tagged `filomesa-media-lifecycle=pending` expire after 1 day.
