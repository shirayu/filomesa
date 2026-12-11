#!/usr/bin/env bash

set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
project_name="filomesa_acceptance_$(date +%s)_$$"
parallel_project_name="${project_name}_parallel"
external_project_name="${project_name}_external_s3"
host_port="${COMPOSE_ACCEPTANCE_PORT:-26100}"
parallel_port="${COMPOSE_ACCEPTANCE_PARALLEL_PORT:-41001}"
source "$repo_root/tests/e2e/compose_runtime.sh"
e2e_select_compose_runtime
compose_override_file="$(mktemp)"
parallel_compose_override_file="$(mktemp)"
external_compose_override_file="$(mktemp)"
e2e_write_acceptance_compose_override "$compose_override_file" "$project_name"
e2e_write_acceptance_compose_override "$parallel_compose_override_file" "$parallel_project_name"
e2e_write_acceptance_compose_override "$external_compose_override_file" "$external_project_name"
claim_file="$(mktemp)"
password_file="$(mktemp)"
secret_values_file="$(mktemp)"
runtime_evidence_file="$(mktemp)"
compose_log_file="$(mktemp)"
bootstrap_failure_log="$(mktemp)"
storage_config_dir="$(mktemp -d)"
keep_volume="${project_name}_preexisting_volume"
external_config_container_name="${external_project_name}_storage_bind_probe"
chmod 600 "$claim_file" "$password_file"
printf '%s' 'Str0ng-Passw0rd!' > "$password_file"
chmod 0777 "$storage_config_dir"
printf '%s\n' 'read-only bind mount acceptance fixture' > "$storage_config_dir/storage.toml"
chmod 0666 "$storage_config_dir/storage.toml"

compose=(
  "${E2E_COMPOSE_COMMAND[@]}" -p "$project_name"
  -f "$repo_root/containers/prod/compose.yaml" -f "$compose_override_file"
)
parallel_compose=(
  "${E2E_COMPOSE_COMMAND[@]}" -p "$parallel_project_name"
  -f "$repo_root/containers/prod/compose.yaml" -f "$parallel_compose_override_file"
)
external_compose=(
  "${E2E_COMPOSE_COMMAND[@]}" -p "$external_project_name"
  -f "$repo_root/containers/prod/compose.yaml"
  -f "$repo_root/containers/prod/compose.external-s3.yaml" -f "$external_compose_override_file"
)

cleanup() {
  "${E2E_CONTAINER_COMMAND[@]}" rm -f "$external_config_container_name" >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  "${parallel_compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  "${external_compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  "${E2E_CONTAINER_COMMAND[@]}" volume rm \
    "${external_project_name}_filomesa-provisioning-state" \
    "${external_project_name}_filomesa-runtime-state" \
    "${external_project_name}_filomesa-postgres-data" \
    "${external_project_name}_legacy-deployment-state" >/dev/null 2>&1 || true
  "${E2E_CONTAINER_COMMAND[@]}" volume rm "$keep_volume" >/dev/null 2>&1 || true
  rm -f "$claim_file" "$password_file" "$secret_values_file" "$runtime_evidence_file"
  rm -f "$compose_log_file" "$bootstrap_failure_log" "$storage_config_dir/storage.toml"
  rm -f "$compose_override_file" "$parallel_compose_override_file" "$external_compose_override_file"
  rmdir "$storage_config_dir" 2>/dev/null || true
}
trap cleanup EXIT

# shellcheck disable=SC1091  # The shared helper path is resolved from the repository root.
. "$repo_root/tests/e2e/e2e_readiness.sh"

FILOMESA_STORAGE_CONFIG_DIR="$storage_config_dir" \
  "${external_compose[@]}" run --detach --name "$external_config_container_name" --no-deps app sh -c \
  'test -r /run/filomesa-storage/storage.toml && if touch /run/filomesa-storage/write-probe; then echo "external storage config mount is writable" >&2; exit 1; fi' \
  >/dev/null
external_config_exit_code=$("${E2E_CONTAINER_COMMAND[@]}" wait "$external_config_container_name")
if [ "$external_config_exit_code" -ne 0 ]; then
  "${E2E_CONTAINER_COMMAND[@]}" logs "$external_config_container_name" >&2
  echo 'external storage config bind mount acceptance failed' >&2
  exit 1
fi
"${E2E_CONTAINER_COMMAND[@]}" rm "$external_config_container_name" >/dev/null

"${E2E_CONTAINER_COMMAND[@]}" volume create "$keep_volume" >/dev/null
FILOMESA_PORT="$host_port" "${compose[@]}" up -d phase-gateway

if ! e2e_wait_for_http_response "http://127.0.0.1:${host_port}/health" /dev/null 60 1 --fail-http; then
  echo 'deployment gateway did not become live; collecting service state' >&2
  "${compose[@]}" ps --all >&2 || true
  "${compose[@]}" logs --no-color phase-gateway setup-web >&2 || true
  exit 1
fi

FILOMESA_PORT="$host_port" "${compose[@]}" run --rm --no-deps db-bootstrap \
  filomesa setup claim --database-url-file /run/filomesa-provisioning/database/operator/database-url > "$claim_file"

COMPOSE_ACCEPTANCE_BASE_URL="http://127.0.0.1:${host_port}" \
  COMPOSE_ACCEPTANCE_BROWSER_PHASE=setup \
  COMPOSE_ACCEPTANCE_CLAIM_FILE="$claim_file" \
  COMPOSE_ACCEPTANCE_PASSWORD_FILE="$password_file" \
  PYTHONPATH="$repo_root" uv run python "$repo_root/tests/e2e/compose_browser_acceptance.py"

# Unchanged infrastructure must survive the handoff; record its container identities first.
handoff_stable_services=(db seaweedfs-master seaweedfs-volume seaweedfs-filer seaweedfs-s3)
ids_before_handoff=()
for service in "${handoff_stable_services[@]}"; do
  service_id="$("${compose[@]}" ps -q "$service")"
  if [ -z "$service_id" ]; then
    echo "service $service has no container before the setup-to-app handoff" >&2
    exit 1
  fi
  ids_before_handoff+=("$service_id")
done

if ! FILOMESA_PORT="$host_port" "${compose[@]}" up -d --no-recreate phase-gateway app; then
  echo 'setup-to-app Compose transition failed; collecting service state' >&2
  "${compose[@]}" ps --all >&2 || true
  "${compose[@]}" logs --no-color db db-bootstrap secret-bootstrap app phase-gateway media-transform >&2 || true
  "${compose[@]}" ps -aq media-transform | xargs -r "${E2E_CONTAINER_COMMAND[@]}" inspect --format '{{json .State.Health}}' >&2 || true
  exit 1
fi

for index in "${!handoff_stable_services[@]}"; do
  service="${handoff_stable_services[$index]}"
  if [ "$("${compose[@]}" ps -q "$service")" != "${ids_before_handoff[$index]}" ]; then
    echo "service $service was recreated by the setup-to-app handoff" >&2
    exit 1
  fi
done

if ! e2e_wait_for_http_response "http://127.0.0.1:${host_port}/ready" /dev/null 60 1 --fail-http; then
  echo 'normal app did not become ready after setup' >&2
  exit 1
fi

COMPOSE_ACCEPTANCE_BASE_URL="http://127.0.0.1:${host_port}" \
  COMPOSE_ACCEPTANCE_BROWSER_PHASE=login \
  COMPOSE_ACCEPTANCE_CLAIM_FILE="$claim_file" \
  COMPOSE_ACCEPTANCE_PASSWORD_FILE="$password_file" \
  PYTHONPATH="$repo_root" uv run python "$repo_root/tests/e2e/compose_browser_acceptance.py"

ready_before_restart="$(e2e_curl_bounded 2 5 --silent --show-error --fail "http://127.0.0.1:${host_port}/ready")"
if e2e_curl_bounded 2 5 --silent --show-error --fail \
  -H 'Accept: application/json' "http://127.0.0.1:${host_port}/setup/status" \
  | grep -q '"installation_status"'; then
  echo 'setup endpoint remained exposed after completion' >&2
  exit 1
fi

# shellcheck disable=SC2016  # The command is intentionally expanded in the app container.
"${compose[@]}" exec -T app sh -c 'find /run/filomesa -type f -print0 | xargs -0 -r cat' > "$secret_values_file"
awk -F: 'NF == 2 && $1 ~ /^[0-9]+$/ {print $2}' "$claim_file" >> "$secret_values_file"
"${compose[@]}" ps -aq | xargs "${E2E_CONTAINER_COMMAND[@]}" inspect > "$runtime_evidence_file"
"${compose[@]}" logs --no-color > "$compose_log_file" 2>&1
cat "$compose_log_file" >> "$runtime_evidence_file"
while IFS= read -r secret_value; do
  [ -n "$secret_value" ] || continue
  if grep -Fq -- "$secret_value" "$runtime_evidence_file"; then
    echo 'plain deployment secret found in inspect or logs' >&2
    exit 1
  fi
done < "$secret_values_file"

FILOMESA_PORT="$parallel_port" "${parallel_compose[@]}" up -d phase-gateway
if ! e2e_wait_for_http_response "http://127.0.0.1:${parallel_port}/health" /dev/null 60 1 --fail-http; then
  echo 'parallel Compose project did not become live' >&2
  exit 1
fi
"${parallel_compose[@]}" down --volumes --remove-orphans >/dev/null
"${E2E_CONTAINER_COMMAND[@]}" volume inspect "$keep_volume" >/dev/null

FILOMESA_PORT="$host_port" "${compose[@]}" restart app >/dev/null
if ! e2e_wait_for_http_response "http://127.0.0.1:${host_port}/ready" /dev/null 60 1 \
  --fail-http --expect-body "$ready_before_restart"; then
  echo 'normal app did not recover after restart' >&2
  exit 1
fi

"${compose[@]}" down --remove-orphans >/dev/null
"${E2E_CONTAINER_COMMAND[@]}" volume rm \
  "${project_name}_filomesa-provisioning-state" "${project_name}_filomesa-runtime-state" >/dev/null
if FILOMESA_PORT="$host_port" "${compose[@]}" up -d app >"$bootstrap_failure_log" 2>&1; then
  :
elif ! grep -qi 'db-bootstrap' "$bootstrap_failure_log"; then
  cat "$bootstrap_failure_log" >&2
  echo 'deployment failed for a reason unrelated to the missing bootstrap state' >&2
  exit 1
fi
sleep 5
if e2e_curl_bounded 2 5 --silent --show-error --fail "http://127.0.0.1:${host_port}/ready" >/dev/null; then
  echo 'application became ready after its deployment state volume was removed' >&2
  exit 1
fi

bash "$repo_root/tests/e2e/compose_failure_acceptance.sh"
