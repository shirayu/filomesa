#!/usr/bin/env bash
# Start the dev SeaweedFS stack for CI and export its credentials via GITHUB_ENV.
# Usage: ci_start_seaweedfs.sh [--with-test-vars]
#   --with-test-vars  also export FILOMESA_STORAGE_TEST_* credentials used by
#                     tests/integration/storage/*.py.
set -euo pipefail

with_test_vars=false
case "${1:-}" in
  "") ;;
  --with-test-vars) with_test_vars=true ;;
  *)
    echo "usage: $0 [--with-test-vars]" >&2
    exit 2
    ;;
esac

compose=(docker compose -p dev-filomesa -f containers/dev/compose.yaml -f containers/dev/compose.ci.yaml)
if ! "${compose[@]}" up -d seaweedfs-master seaweedfs-volume seaweedfs-filer seaweedfs-s3 seaweedfs-s3-init; then
  "${compose[@]}" ps --all
  "${compose[@]}" logs --no-color secret-bootstrap
  exit 1
fi
if ! exit_code=$(timeout 120 docker wait dev-filomesa-seaweedfs-s3-init-1); then
  "${compose[@]}" ps --all
  "${compose[@]}" logs --no-color secret-bootstrap seaweedfs-s3-init
  exit 1
fi
if [ "$exit_code" != "0" ]; then
  "${compose[@]}" ps --all
  "${compose[@]}" logs --no-color secret-bootstrap seaweedfs-s3-init
  exit 1
fi
"${compose[@]}" ps
"${compose[@]}" logs --no-color seaweedfs-s3
curl -v http://localhost:29000 || true
s3_container="$("${compose[@]}" ps -q seaweedfs-s3)"
test -n "$s3_container"
storage_access_key="$(docker exec "$s3_container" cat /run/filomesa/secrets/storage-access-key-id)"
storage_secret_key="$(docker exec "$s3_container" cat /run/filomesa/secrets/storage-secret-access-key)"
test -n "$storage_access_key"
test -n "$storage_secret_key"
echo "::add-mask::$storage_access_key"
echo "::add-mask::$storage_secret_key"
printf 'FILOMESA_STORAGE__ACCESS_KEY_ID=%s\n' "$storage_access_key" >> "$GITHUB_ENV"
printf 'FILOMESA_STORAGE__SECRET_ACCESS_KEY=%s\n' "$storage_secret_key" >> "$GITHUB_ENV"
if [ "$with_test_vars" = true ]; then
  printf 'FILOMESA_STORAGE_TEST_ACCESS_KEY_ID=%s\n' "$storage_access_key" >> "$GITHUB_ENV"
  printf 'FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY=%s\n' "$storage_secret_key" >> "$GITHUB_ENV"
fi
