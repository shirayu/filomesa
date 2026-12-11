#!/usr/bin/env bash

set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
base_name="filomesa_failure_acceptance_$(date +%s)_$$"
source "$repo_root/tests/e2e/compose_runtime.sh"
e2e_select_compose_runtime

run_case() {
  local case_name="$1"
  local mutation_sql="$2"
  local readback_sql="$3"
  local project_name="${base_name}_${case_name}"
  local compose_override_file
  compose_override_file="$(mktemp)"
  e2e_write_acceptance_compose_override "$compose_override_file" "$project_name"
  local compose=(
    "${E2E_COMPOSE_COMMAND[@]}" -p "$project_name"
    -f "$repo_root/containers/prod/compose.yaml" -f "$compose_override_file"
  )

  cleanup_case() {
    "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
    rm -f "$compose_override_file"
  }
  trap cleanup_case RETURN

  "${compose[@]}" up -d db
  local db_id
  db_id="$("${compose[@]}" ps -q db)"
  for attempt in $(seq 1 60); do
    if [ "$("${E2E_CONTAINER_COMMAND[@]}" inspect -f '{{.State.Health.Status}}' "$db_id")" = "healthy" ]; then
      break
    fi
    if [ "$attempt" -eq 60 ]; then
      echo "${case_name}: database did not become healthy" >&2
      return 1
    fi
    sleep 1
  done

  "${compose[@]}" run --rm --no-deps db-bootstrap >/dev/null
  # shellcheck disable=SC2016  # The command is intentionally expanded in the db container.
  "${compose[@]}" exec -T -u 0 db sh -c \
    'PGPASSWORD="$(cat /run/filomesa-provisioning/secrets/postgres-password)" psql -v ON_ERROR_STOP=1 -U filomesa -d filomesa -c "$1"' \
    sh "$mutation_sql" >/dev/null
  local exit_code
  if "${compose[@]}" run --rm --no-deps db-bootstrap >/dev/null 2>&1; then
    exit_code=0
  else
    exit_code=$?
  fi
  if [ "$exit_code" -eq 0 ]; then
    echo "${case_name}: modified database was accepted" >&2
    return 1
  fi

  local readback
  # shellcheck disable=SC2016  # The command is intentionally expanded in the db container.
  readback="$("${compose[@]}" exec -T -u 0 db sh -c \
    'PGPASSWORD="$(cat /run/filomesa-provisioning/secrets/postgres-password)" psql -At -U filomesa -d filomesa -c "$1"' \
    sh "$readback_sql")"
  if [ -z "$readback" ]; then
    echo "${case_name}: failure mutation was repaired or lost" >&2
    return 1
  fi
}

run_case "unversioned" \
  "DELETE FROM public.alembic_version" \
  "SELECT count(*) FROM public.alembic_version"
run_case "unknown-version" \
  "UPDATE public.alembic_version SET version_num = 'unknown-acceptance-version'" \
  "SELECT version_num FROM public.alembic_version WHERE version_num = 'unknown-acceptance-version'"
run_case "schema-drift" \
  "CREATE TABLE public.acceptance_schema_drift (id integer NOT NULL)" \
  "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename = 'acceptance_schema_drift'"
