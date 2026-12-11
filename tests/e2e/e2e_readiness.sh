# E2E server-readiness helper, sourced by tests/e2e/run_e2e.sh.
#
# This file is source-only: it defines the runner-owned health probe and must not
# run side effects when sourced. The timeout argument is an integer number of
# seconds so the production contract remains a single nominal timeout budget;
# the poll interval is fractional because the runner intentionally polls faster
# than once per second.

# e2e_curl_bounded <connect_timeout_seconds> <total_timeout_seconds> <curl args...>
#
# Bound every HTTP request with both curl deadlines and an outer process deadline.
# The outer timeout also covers curl startup and cleanup if curl ignores its own
# transfer deadline.
e2e_curl_bounded() {
  e2e_curl_connect_timeout=$1
  e2e_curl_total_timeout=$2
  shift 2

  timeout --signal=TERM --kill-after=0.1 "$e2e_curl_total_timeout" \
    curl --connect-timeout "$e2e_curl_connect_timeout" --max-time "$e2e_curl_total_timeout" "$@"
}

# e2e_wait_for_http_response <url> <diagnostic_log> <timeout_seconds> <poll_seconds> [--fail-http] [--expect-body <body>]
#
# Wait within one total budget. By default any HTTP response counts as reachable,
# which is used for unauthenticated S3 liveness; --fail-http requires curl success.
e2e_wait_for_http_response() {
  e2e_http_url=$1
  e2e_http_log=$2
  e2e_http_timeout_seconds=$3
  e2e_http_poll_seconds=$4
  shift 4
  e2e_http_fail_http=0
  e2e_http_expect_body=0
  e2e_http_expected_body=''
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --fail-http)
        e2e_http_fail_http=1
        shift
        ;;
      --expect-body)
        e2e_http_expect_body=1
        e2e_http_expected_body=$2
        shift 2
        ;;
      *)
        echo "Unknown HTTP readiness option: $1" >&2
        return 2
        ;;
    esac
  done

  e2e_http_started_us=${EPOCHREALTIME/./}
  e2e_http_deadline_us=$((e2e_http_started_us + e2e_http_timeout_seconds * 1000000))

  while :; do
    e2e_http_now_us=${EPOCHREALTIME/./}
    e2e_http_remaining_us=$((e2e_http_deadline_us - e2e_http_now_us))
    if [ "$e2e_http_remaining_us" -le 0 ]; then
      break
    fi

    if [ "$e2e_http_remaining_us" -ge 1000000 ]; then
      e2e_http_probe_timeout=1
    else
      e2e_http_probe_timeout_ms=$(((e2e_http_remaining_us + 999) / 1000))
      printf -v e2e_http_probe_timeout '0.%03d' "$e2e_http_probe_timeout_ms"
    fi

    e2e_http_curl_args=(--silent --show-error)
    if [ "$e2e_http_fail_http" = "1" ]; then
      e2e_http_curl_args+=(--fail)
    fi
    if [ "$e2e_http_expect_body" = "1" ]; then
      if e2e_http_body=$(e2e_curl_bounded "$e2e_http_probe_timeout" "$e2e_http_probe_timeout" \
        "${e2e_http_curl_args[@]}" "$e2e_http_url" 2>/dev/null); then
        if [ "$e2e_http_body" = "$e2e_http_expected_body" ]; then
          return 0
        fi
      fi
    elif e2e_curl_bounded "$e2e_http_probe_timeout" "$e2e_http_probe_timeout" \
      "${e2e_http_curl_args[@]}" "$e2e_http_url" > /dev/null 2>&1; then
      return 0
    fi

    e2e_http_now_us=${EPOCHREALTIME/./}
    e2e_http_remaining_us=$((e2e_http_deadline_us - e2e_http_now_us))
    if [ "$e2e_http_remaining_us" -le 0 ]; then
      break
    fi
    printf -v e2e_http_remaining_seconds '0.%06d' "$e2e_http_remaining_us"
    e2e_http_sleep_seconds=$(awk -v left="$e2e_http_remaining_seconds" -v poll="$e2e_http_poll_seconds" 'BEGIN { print (left < poll ? left : poll) }')
    sleep "$e2e_http_sleep_seconds"
  done

  echo "HTTP endpoint failed to respond within ${e2e_http_timeout_seconds}s: $e2e_http_url" >&2
  cat "$e2e_http_log" >&2
  return 1
}

# e2e_wait_for_server_readiness <health_url> <server_log> [timeout_seconds] [poll_seconds]
#
# Wait for the owned health endpoint without allowing an individual curl probe to
# outlive the remaining timeout budget. Returns non-zero with the server log when
# the budget is exhausted.
e2e_wait_for_server_readiness() {
  e2e_readiness_url=$1
  e2e_readiness_log=$2
  e2e_readiness_timeout_seconds=${3:-30}
  e2e_readiness_poll_seconds=${4:-0.2}

  if e2e_wait_for_http_response "$e2e_readiness_url" /dev/null \
    "$e2e_readiness_timeout_seconds" "$e2e_readiness_poll_seconds" --fail-http; then
    return 0
  fi
  echo "Server failed to start" >&2
  cat "$e2e_readiness_log" >&2
  return 1
}
