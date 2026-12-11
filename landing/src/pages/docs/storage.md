---
layout: ../../layouts/DocsLayout.astro
pageTitle: Storage and Cleanup
---

# Storage and Cleanup

This page explains external S3-compatible storage, backup boundaries, and
removal of disposable deployments. Commands use Docker Compose; with Podman,
replace `docker compose` with `podman compose`. In `up` commands, replace it with
`podman compose --progress plain` instead so progress output stays readable.

## Use an external S3-compatible service

The default deployment runs bundled SeaweedFS. To use a storage service that
you operate separately, prepare a directory containing `storage.toml` and any
credential files. This override uses Compose `!override`, which requires Docker
Compose 2.24.4 or newer. For example:

```toml
bucket = "filomesa-media"
endpoint_url = "https://s3.example.com"
region = "auto"
access_key_id_file = "access-key-id"
secret_access_key_file = "secret-access-key"
```

Use the actual bucket and endpoint provided by your storage operator. The two
credential file paths are relative to `storage.toml`; each file must contain
one non-empty value without a trailing newline. Keep `storage.toml` and both
credential files owner-only (mode `600`). If the storage provider supplies
credentials through its standard SDK credential chain, omit both credential
file entries.

Start the deployment with the external storage override and the absolute path to
the configuration directory:

```bash
FILOMESA_STORAGE_CONFIG_DIR=/absolute/path/to/storage-config \
  docker compose -p filomesa \
  -f containers/prod/compose.yaml \
  -f containers/prod/compose.external-s3.yaml up -d
```

The directory is mounted read-only in the application. On Docker Desktop or
Podman Desktop, share the directory with the runtime's Linux machine first.
On Windows Podman Desktop, the Podman machine is a separate WSL 2
distribution, so a directory that exists only inside your own WSL 2
distribution (for example `/tmp` or `/home/...`) is not visible to it. A
directory under `/mnt/c` was readable by UID 1000 and read-only in testing.
Host-path sharing and UID 1000 file access remain best-effort. Keep using the same override and `FILOMESA_STORAGE_CONFIG_DIR`
when starting, updating, or recreating this deployment.

The external storage service owns its bucket, credentials, backups, and
abandoned-object lifecycle policy. Removing the Filomesa Compose project does
not remove external objects. Filomesa's own database and state still require
consistent backups.

## Protect deployment data

A recoverable backup must capture a consistent set of the PostgreSQL data,
deployment-state credential files, and bundled object-storage data. Restoring
only part of that set can leave credentials or media references inconsistent.
For external storage, also back up the provider-owned bucket according to its
own backup procedures. Compose does not create or verify backups.

## Uninstall or remove a deployment

To uninstall a regular deployment, follow [Uninstall](/docs/get-started/#uninstall)
in the operation commands. This section explains the scope of that removal and
how to remove a disposable deployment safely.

Use a distinct project name for any deployment whose data may be deleted.
Inspect it before removal:

```bash
docker compose -p filomesa-check -f containers/prod/compose.yaml ps -a
```

Remove its containers and project-owned volumes only when you are certain the
project is disposable:

```bash
docker compose -p filomesa-check -f containers/prod/compose.yaml \
  down --volumes --remove-orphans
```

This permanently deletes that project's database, deployment state, and
bundled storage data. It does not delete images or another project's volumes.
It does not delete external S3 objects. Never use `down --volumes` for the
deployment whose data you want to retain, and do not replace this scoped
cleanup with a host-wide prune command.
