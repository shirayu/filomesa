#!/bin/sh

set -eu

provisioning_root=/run/filomesa-provisioning
runtime_root=/run/filomesa
provisioning_bundle_root="$provisioning_root/secrets"
runtime_bundle_root="$runtime_root/secrets"
provisioning_database_root="$provisioning_root/database"
runtime_database_root="$runtime_root/database"
environment_file="$runtime_root/dev-environment"

filomesa bootstrap compose-secrets \
  --provisioning-bundle "$provisioning_bundle_root" \
  --runtime-bundle "$runtime_bundle_root" \
  --provisioning-database-root "$provisioning_database_root" \
  --runtime-database-root "$runtime_database_root"

write_export_from_file() {
  variable_name=$1
  value_file=$2
  printf "export %s='%s'\n" "$variable_name" "$(cat "$value_file")"
}

umask 077
{
  write_export_from_file FILOMESA_DATABASE_PROVISIONING_URL "$provisioning_database_root/provisioning/database-url"
  write_export_from_file FILOMESA_DATABASE_URL "$runtime_database_root/runtime/database-url"
  write_export_from_file FILOMESA_DATABASE_RUNTIME_LOGIN "$provisioning_bundle_root/runtime-database-login"
  write_export_from_file FILOMESA_DATABASE_RUNTIME_PASSWORD "$provisioning_bundle_root/runtime-database-password"
  write_export_from_file FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER "$runtime_bundle_root/auth-refresh-token-hash-pepper"
  write_export_from_file FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER "$runtime_bundle_root/auth-session-token-hash-pepper"
  write_export_from_file FILOMESA_STORAGE__ACCESS_KEY_ID "$runtime_bundle_root/storage-access-key-id"
  write_export_from_file FILOMESA_STORAGE__SECRET_ACCESS_KEY "$runtime_bundle_root/storage-secret-access-key"
  printf '%s\n' \
    "export FILOMESA_DATABASE_PROVISIONING_URL_FILE=$provisioning_database_root/provisioning/database-url" \
    "export FILOMESA_DATABASE_OPERATOR_URL_FILE=$provisioning_database_root/operator/database-url" \
    "export FILOMESA_DATABASE_RUNTIME_URL_FILE=$runtime_database_root/runtime/database-url" \
    "export FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE=$runtime_bundle_root/runtime-write-epoch-token" \
    "export FILOMESA_SECRET_BUNDLE_DIR=$provisioning_bundle_root"
} >"$environment_file"
chmod 600 "$environment_file"
