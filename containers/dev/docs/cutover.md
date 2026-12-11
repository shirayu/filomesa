# Disposable FiloMesa cutover for an existing experiment

This is a one-shot re-provisioning procedure for an experimental environment.
Confirm that all application data may be discarded before starting. It does not
provide compatibility with the previous deployment and must not be used as a
production migration.

1. Record the exact previous Compose project name, container names, volume
   names, and storage bucket owned by the experiment. Set those values as
   operator-local `OLD_*` variables; do not infer resource names from a broad
   host-wide listing.
2. Stop the recorded project and drain its connections with the same Compose
   files. Do not use `down -v`.
3. Remove only the recorded database, repository, SeaweedFS, deployment-state,
   and experiment-owned storage resources. Do not remove the home volume yet.
4. Create `dev-filomesa_filomesa-home` (the explicit name used by the new Compose file) and copy the old home volume into it with
   a temporary container. Move the recorded `OLD_STATE_DIR` to
   `.local/state/filomesa`, then independently record and compare the source and
   destination file count and total size. Keep the export/import result as the
   copy evidence; a tree checksum may be recorded as supplementary evidence when
   the volume size makes it practical.
5. Remove the old home volume only after the file count and total size match,
   the export/import operation succeeds, and the destination volume passes
   `docker volume inspect` plus the post-start home mount/readback check.
6. Start the project with the new Compose files and `-p dev-filomesa`. The
   previous login session is invalid after the cookie rename, so log in again.
7. Read back the new database from `pg_database`; read back provisioning,
   runtime, and operator logins and capability roles from `pg_roles`; verify
   grants, the new secret bundle, storage bucket and lifecycle tag, runtime
   paths, Compose health, application connectivity, and the new home mount.

Do not rename the old database or roles with SQL, copy storage objects, or reuse
the old secret bundle. If any step fails, fix the operator-owned input and rerun
this re-provisioning procedure from the beginning.
