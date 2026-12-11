#!/usr/bin/env bash
# E2E orchestration invoked from taskfiles/Taskfile.test.yml (task e2e:_core).
#
# Owns the shell-side E2E run contract: test database provisioning, the application
# server lifecycle (started under tests/e2e/server_launcher.py), the pytest invocation
# under tests/e2e/watchdog.py, and idempotent cleanup on normal exit and on
# INT/TERM/HUP. SIGKILL-style parent loss never runs these traps; the launcher's
# parent-death signal covers that path (docs/cross-cutting/test.e2e.md "Operations").
#
# Runs under real bash on purpose: go-task executes inline task commands with a
# restricted shell interpreter that cannot register signal traps, so the Taskfile
# delegates here. The stable contracts (random port, isolated per-run database,
# 30s per-test timeout, 600s no-progress watchdog) are preserved.
#
# Inputs arrive as environment variables rendered by the Taskfile (see the required
# guards below) plus positional arguments: the pytest selection, then `--e2e-args`,
# then the xdist flags. The two groups stay positional so user-supplied CLI_ARGS keep
# exactly the shell word semantics the inline Taskfile version had. This is not a
# general-purpose runner.
#
# E2E_JUNIT_XML and E2E_OPERATIONS_JSON are run-level artifacts consumed by the
# full E2E operations receipt (docs/cross-cutting/test.e2e.md "Operations").

set -eu

for e2e_required in \
  E2E_PYTHON E2E_PYTEST E2E_INIT_DB E2E_CLEANUP_LIB \
  E2E_DB_BASE_URL E2E_PACKAGE_NAME E2E_PYTEST_CACHE_DIR \
  E2E_BROWSER_ARGS E2E_JUNIT_XML E2E_OPERATIONS_JSON
do
  if [ -z "${!e2e_required:-}" ]; then
    echo "run_e2e: required environment variable $e2e_required is not set" >&2
    exit 2
  fi
done

E2E_TARGET_ARGS=()
E2E_XDIST_ARGS=()
e2e_seen_args_separator=0
for e2e_arg in "$@"; do
  if [ "$e2e_arg" = "--e2e-args" ]; then
    e2e_seen_args_separator=1
    continue
  fi
  if [ "$e2e_seen_args_separator" = "0" ]; then
    E2E_TARGET_ARGS+=("$e2e_arg")
  else
    E2E_XDIST_ARGS+=("$e2e_arg")
  fi
done
if [ "$e2e_seen_args_separator" = "0" ]; then
  echo "run_e2e: missing --e2e-args separator in arguments" >&2
  exit 2
fi

# E2E_PYTHON / E2E_PYTEST are command prefixes (e.g. "uv run python") that may
# contain multiple words; split them once so every invocation below stays a
# properly quoted argument vector.
read -r -a E2E_PYTHON_CMD <<< "$E2E_PYTHON"
read -r -a E2E_PYTEST_CMD <<< "$E2E_PYTEST"
read -r -a E2E_BROWSER_CMD <<< "$E2E_BROWSER_ARGS"

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$REPO_ROOT"
export FILOMESA_WORKFLOW_PRESETS_DIR="$REPO_ROOT/examples/workflow"

E2E_RUN_ID=$(
  "${E2E_PYTHON_CMD[@]}" -c 'from tests.e2e.run_identity import build_e2e_run_id; print(build_e2e_run_id())'
)
export E2E_RUN_ID
export E2E_FAILURE_ARTIFACT_DIR="$REPO_ROOT/artifacts/e2e/failures/$E2E_RUN_ID"

if [ -z "${FILOMESA_E2E_DATABASE_URL:-}" ] && [ -z "${FILOMESA_DATABASE_PROVISIONING_URL:-}" ] && [ -n "${FILOMESA_DATABASE_URL:-}" ]; then
  "${E2E_PYTHON_CMD[@]}" -c 'import os; from sqlalchemy.engine import make_url; value = os.environ.get("FILOMESA_DATABASE_URL", ""); username = make_url(value).username; suffix = f" Username from FILOMESA_DATABASE_URL: {username}." if username else ""; print("FILOMESA_DATABASE_URL is runtime-only and cannot be used for E2E database provisioning. Set FILOMESA_E2E_DATABASE_URL or FILOMESA_DATABASE_PROVISIONING_URL." + suffix)'
  exit 1
fi

TEST_TMP_DIR=$(mktemp -d)
TEST_PID_FILE="$TEST_TMP_DIR/server.pid"
TEST_SERVER_LOG="$TEST_TMP_DIR/server.log"
TEST_HEARTBEAT_DIR="$TEST_TMP_DIR/heartbeat"
mkdir -p "$TEST_HEARTBEAT_DIR"
TEST_PORT=$("${E2E_PYTHON_CMD[@]}" -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1]); s.close()")
TEST_DB_NAME=$("${E2E_PYTHON_CMD[@]}" -c "import uuid; print('filomesa_e2e_' + uuid.uuid4().hex[:12])")
TEST_RUNTIME_LOGIN=$("${E2E_PYTHON_CMD[@]}" -c "import uuid; print('filomesa_e2e_runtime_' + uuid.uuid4().hex[:12])")
export E2E_BASE_URL="http://localhost:$TEST_PORT"
export E2E_FRONTEND_URL="http://localhost:$TEST_PORT"
# E2E serves local HTTP. The startup flag permits insecure settings but does not
# change them; disable Secure so HTTP clients return the session cookie.
export FILOMESA_AUTH__COOKIE_SECURE=false
export FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER="${FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER:-e2e-refresh-token-hash-pepper-000000}"
export FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER="${FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER:-e2e-auth-session-token-pepper-0000000}"
# E2E provisions and starts the server with an inline token; do not inherit the
# development container's file-backed source into the server configuration.
unset FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE
export FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN="${FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN:-e2e-runtime-write-token-000000000000000000000}"
export FILOMESA_STORAGE__BUCKET="${FILOMESA_STORAGE__BUCKET:-filomesa-media}"
export FILOMESA_STORAGE__ACCESS_KEY_ID="${FILOMESA_STORAGE__ACCESS_KEY_ID:-filomesa}"
export FILOMESA_STORAGE__SECRET_ACCESS_KEY="${FILOMESA_STORAGE__SECRET_ACCESS_KEY:-filomesa_secret}"
export FILOMESA_STORAGE__REGION="${FILOMESA_STORAGE__REGION:-us-east-1}"
if [ -z "${FILOMESA_STORAGE__ENDPOINT_URL:-}" ]; then
  if getent hosts seaweedfs-s3 >/dev/null 2>&1; then
    export FILOMESA_STORAGE__ENDPOINT_URL="http://seaweedfs-s3:8333"
  else
    export FILOMESA_STORAGE__ENDPOINT_URL="http://localhost:29000"
  fi
fi

# Server lifecycle ownership: this script stops the server and drops the test
# database on normal exit and on INT/TERM/HUP via the idempotent cleanup below;
# the pytest watchdog owns only the pytest process group, never the server.
. "$E2E_CLEANUP_LIB"
. "$(dirname "$E2E_CLEANUP_LIB")/e2e_readiness.sh"
TEST_SERVER_WRAPPER_PID=""
cleanup_done=0
cleanup_failed=0
cleanup() {
  if [ "$cleanup_done" = "1" ]; then
    return 0
  fi
  cleanup_done=1
  echo "Cleaning up..."
  e2e_stop_pid_file "$TEST_PID_FILE" 10 || cleanup_failed=1
  if [ -n "$TEST_SERVER_WRAPPER_PID" ]; then
    # A non-zero wrapper status is expected here: cleanup just terminated its
    # server child. The wait reaps the supervisor so no launcher survives.
    wait "$TEST_SERVER_WRAPPER_PID" 2>/dev/null || true
  fi
  rm -rf "$TEST_TMP_DIR"
  # One process independently attempts the runtime-login drop and the database
  # drop, and reports non-zero if either fails; see setup/cleanup ownership above.
  "${E2E_PYTHON_CMD[@]}" "$E2E_INIT_DB" "$E2E_DB_BASE_URL" --cleanup-run "$TEST_DB_NAME" --runtime-login "$TEST_RUNTIME_LOGIN" || cleanup_failed=1
  return 0
}
trap 'main_status=$?; cleanup; if [ "$main_status" -ne 0 ]; then exit "$main_status"; fi; if [ "$cleanup_failed" -ne 0 ]; then exit 1; fi' EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM HUP

echo "Waiting for S3 endpoint to be ready..."
if e2e_wait_for_http_response "$FILOMESA_STORAGE__ENDPOINT_URL" /dev/null 30 1; then
  echo "S3 endpoint is ready"
else
  echo "S3 endpoint failed to become ready" >&2
  exit 1
fi

echo "Setting up test database $TEST_DB_NAME and runtime login..."
# One process creates the database, initializes its schema/fixtures, and
# provisions the runtime-capability login for server startup.
export FILOMESA_DATABASE_URL=$(
  "${E2E_PYTHON_CMD[@]}" "$E2E_INIT_DB" "$E2E_DB_BASE_URL" --setup-run "$TEST_DB_NAME" \
    --runtime-login "$TEST_RUNTIME_LOGIN" \
    --epoch-token "$FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN"
)

echo "Starting server on port $TEST_PORT..."
python_bin=$("${E2E_PYTHON_CMD[@]}" -c 'import sys; print(sys.executable)')
# The launcher supervises the server: it records the actual server pid in the pid
# file and terminates the server when this script disappears, even without running
# the traps above (see tests/e2e/server_launcher.py). It must run under the direct
# interpreter rather than `uv run`, which forks: an intermediate parent would
# outlive a SIGKILLed shell and defeat the parent-death signal.
"$python_bin" -m tests.e2e.server_launcher \
  --pid-file "$TEST_PID_FILE" \
  --log-file "$TEST_SERVER_LOG" \
  -- \
  env FILOMESA_API__HOST=127.0.0.1 FILOMESA_API__PORT="$TEST_PORT" \
  "$python_bin" -m "$E2E_PACKAGE_NAME" server start --allow-insecure-cookies &
TEST_SERVER_WRAPPER_PID=$!

echo "Waiting for server to be ready..."
if e2e_wait_for_server_readiness "http://localhost:$TEST_PORT/health" "$TEST_SERVER_LOG"; then
  echo "Server is ready"
else
  exit 1
fi

E2E_MARK_EXPRESSION="${E2E_MARK_EXPRESSION:-e2e and not controlled_model_selection}"
E2E_COLLECTION_OUTPUT="$TEST_TMP_DIR/collection.txt"
echo "Collecting E2E node inventory..."
if ! "${E2E_PYTEST_CMD[@]}" \
  "${E2E_TARGET_ARGS[@]}" \
  -m "$E2E_MARK_EXPRESSION" \
  -o cache_dir="$E2E_PYTEST_CACHE_DIR" \
  "${E2E_BROWSER_CMD[@]}" \
  --collect-only -q --disable-warnings \
  "${E2E_XDIST_ARGS[@]}" > "$E2E_COLLECTION_OUTPUT" 2>&1; then
  echo "E2E collection failed; no operations receipt was written" >&2
  cat "$E2E_COLLECTION_OUTPUT" >&2
  exit 1
fi
E2E_EXECUTION_MODE="${MODEL_SELECTION_EXECUTION_MODE:-normal}"
E2E_METADATA_ARGS=(
  --write-operations-json "$E2E_OPERATIONS_JSON"
  --run-id "$E2E_RUN_ID"
  --collection-output "$E2E_COLLECTION_OUTPUT"
  --junit-xml "$E2E_JUNIT_XML"
  --execution-mode "$E2E_EXECUTION_MODE"
)
for e2e_target_arg in "${E2E_TARGET_ARGS[@]}"; do
  E2E_METADATA_ARGS+=("--target-arg=$e2e_target_arg")
done
for e2e_xdist_arg in "${E2E_XDIST_ARGS[@]}"; do
  E2E_METADATA_ARGS+=("--xdist-arg=$e2e_xdist_arg")
done

E2E_JUNIT_ARGS=(--junit-xml "$E2E_JUNIT_XML")
rm -f "$E2E_JUNIT_XML" "$E2E_OPERATIONS_JSON"

echo "Running E2E tests..."
pytest_status=0
"${E2E_PYTHON_CMD[@]}" -m tests.e2e.watchdog \
  --server-log "$TEST_SERVER_LOG" \
  --server-pid-file "$TEST_PID_FILE" \
  --heartbeat-dir "$TEST_HEARTBEAT_DIR" \
  --artifact-dir "$E2E_FAILURE_ARTIFACT_DIR" \
  -- \
  env E2E_HEARTBEAT_DIR="$TEST_HEARTBEAT_DIR" \
  E2E_FAILURE_ARTIFACT_DIR="$E2E_FAILURE_ARTIFACT_DIR" \
  "${E2E_PYTEST_CMD[@]}" "${E2E_TARGET_ARGS[@]}" -m "$E2E_MARK_EXPRESSION" -o cache_dir="$E2E_PYTEST_CACHE_DIR" --durations=10 "${E2E_JUNIT_ARGS[@]}" "${E2E_BROWSER_CMD[@]}" "${E2E_XDIST_ARGS[@]}" ||
  pytest_status=$?

operations_status=0
if "${E2E_PYTHON_CMD[@]}" -m scripts.packages.test_quality.full_e2e_operations_receipt \
  "${E2E_METADATA_ARGS[@]}"; then
  :
else
  operations_status=$?
  echo "E2E operations metadata could not be written" >&2
fi

receipt_status=0
e2e_is_full_run=0
if [ "${#E2E_TARGET_ARGS[@]}" -eq 1 ]; then
  case "${E2E_TARGET_ARGS[0]}" in
    tests/e2e/|*/tests/e2e/) e2e_is_full_run=1 ;;
  esac
fi
if [ "$e2e_is_full_run" = "1" ]; then
  if [ "$operations_status" -eq 0 ] && "${E2E_PYTHON_CMD[@]}" -m scripts.packages.test_quality.full_e2e_operations_receipt \
    --junit-xml "$E2E_JUNIT_XML" \
    --operations-json "$E2E_OPERATIONS_JSON"; then
    :
  else
    receipt_status=$?
    echo "E2E full-run operations receipt was rejected" >&2
  fi
fi

if [ "$pytest_status" -ne 0 ]; then
  echo "--- E2E server log tail (last 120 lines) ---"
  tail -n 120 "$TEST_SERVER_LOG"
  # W2 classification is pure and independently tested. A watchdog no-progress
  # timeout (124) still owns process-group cleanup and its diagnostic; the helper
  # only confirms the precedence and the runner preserves the original exit code.
  e2e_failure_classification=$(
    "${E2E_PYTHON_CMD[@]}" -m scripts.packages.test_quality.e2e_failure_classification \
      --pytest-exit-code "$pytest_status" \
      --server-log "$TEST_SERVER_LOG"
  )
  if [ "$pytest_status" -ne 124 ]; then
    echo "--- E2E test-operations classification ---"
    echo "$e2e_failure_classification"
  fi
fi
if [ "$pytest_status" -ne 0 ]; then
  exit "$pytest_status"
fi
if [ "$operations_status" -ne 0 ] || [ "$receipt_status" -ne 0 ]; then
  exit 1
fi
rmdir "$E2E_FAILURE_ARTIFACT_DIR" 2>/dev/null || true
exit 0
