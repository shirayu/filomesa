# E2E server-stop helpers, sourced by tests/e2e/run_e2e.sh (invoked from
# taskfiles/Taskfile.test.yml task e2e:_core).
#
# Ownership boundary (see docs/cross-cutting/test.e2e.md "Operations"): these functions
# own the stop side of the E2E application server for normal task exit and INT/TERM/HUP
# cancellation. tests/e2e/server_launcher.py additionally keeps the server subordinate
# to the task shell via a parent-death signal, covering parent loss that never runs
# these traps (e.g. SIGKILL). tests/e2e/watchdog.py owns only pytest no-progress
# detection and stopping the pytest process group.
#
# This file is source-only: it defines functions and must not run side effects when
# sourced. Keep it dependency-free (POSIX sh plus fractional sleep) so cleanup still
# works when the Python environment is already broken.

# e2e_pid_is_running <pid>
#
# True when <pid> is a live process still holding resources. A zombie counts as
# gone: it keeps no sockets, files, or memory — only a process-table entry that
# its parent (the launcher, or init after reparenting) reaps momentarily. Plain
# `kill -0` cannot make that distinction, which would make cleanup wait out the
# full grace period against an already-stopped server. Where the kernel does not
# expose /proc process state, fall back to the kill -0 semantics.
_e2e_pid_is_running() {
  case "$1" in
    '' | *[!0-9]*)
      # Not a pid: refuse to probe. An empty pid would otherwise collapse
      # /proc//stat into /proc/stat (kernel-wide statistics) and report
      # "running" forever.
      return 1
      ;;
  esac
  if [ -r "/proc/$1/stat" ]; then
    e2e_stat=$(cat "/proc/$1/stat" 2>/dev/null) || return 1
    # Format: "pid (comm) state ppid ..."; comm may contain spaces or parens, so
    # strip through the last ") " before reading the state field.
    e2e_after_comm=${e2e_stat##*) }
    case "$e2e_after_comm" in
      Z*) return 1 ;;
      *) return 0 ;;
    esac
  fi
  kill -0 "$1" 2>/dev/null
}

# e2e_stop_pid_file <pid_file> [grace_seconds]
#
# Stop the process recorded in <pid_file>: SIGTERM first, SIGKILL if the process is
# still alive after the integer grace period. Idempotent by contract: a missing pid
# file, an unusable pid value, or an already-exited pid is treated as success, because
# an absent process is the desired end state. Returns 1 only when a live process could
# not be killed, so callers can surface the failure instead of hiding it.
e2e_stop_pid_file() {
  e2e_pid_file=$1
  e2e_grace_seconds=${2:-10}

  if [ ! -f "$e2e_pid_file" ]; then
    return 0
  fi
  e2e_pid=$(cat "$e2e_pid_file" 2>/dev/null || true)
  rm -f "$e2e_pid_file"

  case "$e2e_pid" in
    '' | *[!0-9]*)
      echo "e2e_stop_pid_file: no usable pid recorded; nothing to stop" >&2
      return 0
      ;;
  esac

  if ! _e2e_pid_is_running "$e2e_pid"; then
    # Already exited; a dead pid is the normal case, not an error.
    return 0
  fi

  kill -TERM "$e2e_pid" 2>/dev/null || true
  e2e_deadline=$((e2e_grace_seconds * 5))
  e2e_i=0
  while [ "$e2e_i" -lt "$e2e_deadline" ]; do
    if ! _e2e_pid_is_running "$e2e_pid"; then
      return 0
    fi
    sleep 0.2
    e2e_i=$((e2e_i + 1))
  done

  echo "e2e_stop_pid_file: pid $e2e_pid ignored SIGTERM for ${e2e_grace_seconds}s; sending SIGKILL" >&2
  kill -KILL "$e2e_pid" 2>/dev/null || true
  e2e_i=0
  while [ "$e2e_i" -lt 10 ]; do
    if ! _e2e_pid_is_running "$e2e_pid"; then
      return 0
    fi
    sleep 0.2
    e2e_i=$((e2e_i + 1))
  done

  echo "e2e_stop_pid_file: pid $e2e_pid is still alive after SIGKILL" >&2
  return 1
}
