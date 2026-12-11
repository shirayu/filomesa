#!/bin/sh

set -eu

provisioning_root=${FILOMESA_DEV_PROVISIONING_ROOT:-/run/filomesa-provisioning}
runtime_root=${FILOMESA_DEV_RUNTIME_ROOT:-/run/filomesa}

filomesa db provision \
  --database-url-file "$provisioning_root/database/provisioning/database-url" \
  --runtime-write-epoch-token-file "$runtime_root/secrets/runtime-write-epoch-token" \
  --non-interactive \
  --initialize-if-empty

filomesa db provision-capability-logins \
  --provisioning-url-file "$provisioning_root/database/provisioning/database-url" \
  --operator-url-file "$provisioning_root/database/operator/database-url" \
  --secret-bundle "$provisioning_root/secrets"

environment_file="$runtime_root/dev-environment"
database_bootstrapped_export='export FILOMESA_DEV_DATABASE_BOOTSTRAPPED=true'
if ! grep -qxF "$database_bootstrapped_export" "$environment_file"; then
  printf '\n%s\n' "$database_bootstrapped_export" >>"$environment_file"
fi
