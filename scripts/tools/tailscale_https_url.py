"""Print the Tailscale HTTPS URL from status JSON read on stdin."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import cast


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int, help="HTTPS port configured for Tailscale Serve")
    return parser


def _dns_name(status: object) -> str | None:
    if not isinstance(status, dict):
        return None
    self_status = cast("dict[str, object]", status).get("Self")
    if not isinstance(self_status, dict):
        return None
    dns_name = cast("dict[str, object]", self_status).get("DNSName")
    return dns_name if isinstance(dns_name, str) else None


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 1 <= args.port <= 65535:
        print("Port must be between 1 and 65535.", file=sys.stderr)
        return 2

    try:
        status: object = json.loads(sys.stdin.read())
    except json.JSONDecodeError as error:
        print(f"Could not read Tailscale status: {error}", file=sys.stderr)
        return 1

    dns_name = _dns_name(status)
    if dns_name is None:
        print("Could not read Tailscale status: expected Self.DNSName to be a string.", file=sys.stderr)
        return 1

    dns_name = dns_name.rstrip(".")
    if not dns_name:
        print("Tailscale did not report this node's DNS name. Sign in to Tailscale and try again.", file=sys.stderr)
        return 1

    print(f"https://{dns_name}:{args.port}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
