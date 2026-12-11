#!/bin/sh
# Recover a schema-drifted dev Compose database from the host: plan, apply,
# and re-verify db-bootstrap. See README.md "Recovering a schema-drifted
# database from the host".
#
# Uses `compose run --rm db-bootstrap` so the same command works with either
# Docker Compose or Podman Compose. Set CONTAINER_ENGINE=podman to use Podman
# Compose instead of the default docker.

set -eu

CDPATH=
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)

engine=${CONTAINER_ENGINE:-docker}

# Wraps `$engine compose -f $script_dir/compose.yaml "$@"` (plus
# compose.podman.yaml for Podman). A function (rather
# than a string expanded unquoted at each call site) keeps script_dir intact
# as one argument even when the repo is checked out under a path with spaces.
compose() {
  if [ "$engine" = podman ]; then
    # Rootless Podman needs the keep-id overlay to read owner-only credentials.
    "$engine" compose -f "$script_dir/compose.yaml" -f "$script_dir/compose.podman.yaml" "$@"
  else
    "$engine" compose -f "$script_dir/compose.yaml" "$@"
  fi
}

provisioning_url_path=/run/filomesa-provisioning/database/provisioning/database-url
common_args="--database-url-file $provisioning_url_path"

# run_in_bootstrap reads the container command from $bootstrap_command.
run_in_bootstrap() {
  # Redirect stdin from /dev/null: without -T/--no-TTY, `compose run` forwards
  # this script's stdin to the container, starving the `read` prompts below.
  compose run --rm db-bootstrap \
    /bin/sh -c "$bootstrap_command" < /dev/null
}

# Prompts with $1, reads a y/N answer, and returns success only on y/Y.
confirm() {
  printf '\n%s [y/N] ' "$1"
  read -r reply
  case "$reply" in
    y | Y) return 0 ;;
    *) return 1 ;;
  esac
}

echo "== Migration plan =="
bootstrap_command="filomesa db migrate plan $common_args"
run_in_bootstrap

confirm "Apply the plan above with --confirm-quiesced?" || {
  echo "Aborted."
  exit 1
}

echo "== Applying migration =="
bootstrap_command="filomesa db migrate apply $common_args --confirm-quiesced"
run_in_bootstrap

echo "== Re-running db-bootstrap verification =="
compose up -d --no-recreate db-bootstrap
compose logs db-bootstrap --tail 20

echo "== Restarting dev service =="
compose up -d
