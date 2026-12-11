#!/usr/bin/env bash
# shellcheck disable=SC2034  # The selected arrays are consumed by scripts that source this file.

e2e_select_compose_runtime() {
  case "${COMPOSE_ACCEPTANCE_ENGINE:-docker}" in
    docker)
      E2E_CONTAINER_COMMAND=(docker)
      E2E_COMPOSE_COMMAND=(docker compose)
      ;;
    podman)
      E2E_CONTAINER_COMMAND=(podman)
      E2E_COMPOSE_COMMAND=(podman compose)
      ;;
    *)
      echo "COMPOSE_ACCEPTANCE_ENGINE must be docker or podman" >&2
      return 2
      ;;
  esac
}

e2e_write_acceptance_compose_override() {
  local override_path="$1"
  local project_name="$2"
  local legacy_volume_name="${project_name}_legacy-deployment-state"

  cat > "$override_path" <<EOF
volumes:
  filomesa-legacy-deployment-state:
    name: ${legacy_volume_name}
EOF
}
