---
layout: ../../layouts/DocsLayout.astro
pageTitle: Database and Credential Maintenance
---

# Database and Credential Maintenance

These procedures affect persisted production state. Run them from the
repository root with the same Compose project and runtime as the deployment.
Examples use Docker Compose; with Podman, replace `docker compose` with
`podman compose`; in `up` commands, replace it with
`podman compose --progress plain` instead so progress output stays readable.
Before either procedure, confirm that you have a recent, restorable backup of the complete deployment state described in
[Storage and Cleanup](/docs/storage/#protect-deployment-data).

## Recover a database after a schema update

If startup reports that the retained database schema is behind the current
application, apply the migration before restarting normal traffic. Confirm
that a recent, restorable backup exists. Stop the application writers,
including any background writer outside this Compose project:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml stop app phase-gateway setup-web
```

Review the migration plan using the provisioning URL file mounted in the
`db-bootstrap` service:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml run --rm \
  db-bootstrap filomesa db migrate plan \
  --database-url-file /run/filomesa-provisioning/database/provisioning/database-url
```

Apply the reviewed plan only after confirming the writers are stopped and the
backup is restorable:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml run --rm \
  db-bootstrap filomesa db migrate apply --confirm-quiesced \
  --database-url-file /run/filomesa-provisioning/database/provisioning/database-url
```

Then rerun database provisioning verification and restart the deployment:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml up -d --no-recreate db-bootstrap
docker compose -p filomesa -f containers/prod/compose.yaml up -d
```

`--confirm-quiesced` records your confirmation; it does not stop services or
check that a backup exists. Do not apply a migration while any application
writer is active. Schema migrations do not convert arbitrary application data;
if the release notes require a data conversion, follow that release's separate
migration instructions.

## Complete a password storage cutover

A release may stop accepting passwords stored in an older hash format. Review
the release notes and prepare a recent, restorable database backup before
starting. Keep the application in maintenance until every local user password
has been reset.

Stop all application writers:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml stop app phase-gateway setup-web
```

Repair the database artifacts using the provisioning URL file mounted in
`db-bootstrap`:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml run --rm --no-deps \
  -e FILOMESA_DATABASE_URL_FILE=/run/filomesa-provisioning/database/provisioning/database-url \
  db-bootstrap filomesa db repair-artifacts --confirm-quiesced
```

Reset the administrator first. The command prompts for the new password
without displaying it:

```bash
docker compose -p filomesa -f containers/prod/compose.yaml run --rm --no-deps \
  db-bootstrap filomesa db users reset-password admin
```

Sign in as the administrator and verify access before resetting each remaining
local user with the same command and that user's name. Keep the deployment in
maintenance until all required passwords have been reset. Each command changes
one account atomically; it does not migrate the old password hash.
