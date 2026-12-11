#!/bin/sh
# Print the host address used by the development stack's published web ports.
#   local   -> 127.0.0.1
#   tailnet -> the host's Tailscale IPv4 address
set -eu

case "${1:-}" in
  local)
    echo 127.0.0.1
    ;;
  tailnet)
    address="$(tailscale ip -4 2>/dev/null | head -n 1)" || address=""
    case "$address" in
      *[!0-9.]* | "")
        echo "ERROR: Tailnet access requires an active Tailscale IPv4 address" >&2
        exit 1
        ;;
    esac
    echo "$address"
    ;;
  *)
    echo "ERROR: development access mode must be 'local' or 'tailnet'" >&2
    exit 1
    ;;
esac
