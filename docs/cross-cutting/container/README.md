# Cross-Cutting / Container

Container documentation records the stable service and secret-boundary
contracts of the Compose deployments, not their current image tags, service
names, or Compose flags. Trust the Compose files under `containers/` for the
exhaustive current inventory.

The dependency update task refreshes shared Postgres and SeaweedFS tags from
Docker Hub and applies each selected tag to Compose and CI references. The
Python, Node, and uv images in the production Dockerfile follow `mise.lock`
through the toolchain synchronization task. A lint check keeps the shared
service tags aligned across their Compose and CI definitions.

- [Topology](topology.md): shared bootstrap/credential design, startup
  order, and the service/volume inventory for both deployments.
- [Development Container](dev.md): development environment contract and
  dev-only extensions.
- [Production Container](prod.md): production deployment topology
  ownership and hardening contract.
- [Production Build and Compatibility](prod-build.md): image revision
  metadata, build command, and version-info contract.
- [Podman Healthcheck Risk](prod-podman-healthcheck.md): rootless Podman
  `exec` incompatibility and its temporary workaround.
