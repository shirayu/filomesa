# Cross-Cutting / Container / Production / Build and Compatibility

Part of the [production container contract](prod.md).

The production image records the Git commit used as its source revision in
both the OCI image label and the runtime version-info API. Pass the full commit
SHA as a build argument for direct Docker builds and as a Compose interpolation
variable for Compose builds. If omitted, the image reports `unknown` rather than
claiming a source revision.

To build the production image with a custom tag, run this command from the
repository root:

```bash
FILOMESA_BUILD_REVISION="$(git rev-parse HEAD)" \
  docker build --build-arg FILOMESA_BUILD_REVISION -f containers/prod/Dockerfile -t localhost/filomesa-prod:custom .
```

The full commit SHA is available as the
`org.opencontainers.image.revision` image label and as
`build.source_revision` from the administrator-only `GET
/api/admin/version-info` endpoint. To inspect the label for the example image,
run:

```bash
docker image inspect localhost/filomesa-prod:custom --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}'
```

The API value and image label identify the same source commit. For Compose
images, inspect the `localhost/filomesa-prod:latest` tag instead.

Administrators can read the installed application version, source commit,
runtime contract version, workflow schema version, and supported portable
export versions from the admin version-info API. The response groups build
identity, internal protocol versions, and user import/export formats; it reads
each value from its existing owner. The response also carries a `database`
section with the PostgreSQL server version and the applied Alembic revisions
compared with the head this application expects; when the database cannot be
read in time, only that section reports `unavailable`. The administrator-only
`/api/status` response is separate and reports component reachability. The source commit identifies the build's Git revision
and does not attest that the image is reproducible.

Existing production deployments must be recreated with a fresh PostgreSQL data
volume and both new credential volumes. The previous shared deployment-state
volume and retained database are not migrated, except that the runtime
write-epoch token may be recovered from the previous volume as described in the [Deployment Contract](prod.md#deployment-contract);
preserve any required data separately before recreating the deployment.
