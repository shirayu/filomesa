"""Read the peer address for a one-time HTTPS request from Compose logs."""

from __future__ import annotations

import argparse
import ipaddress
import shlex
import subprocess
import sys
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_PRODUCTION_COMPOSE_FILE = _REPOSITORY_ROOT / "containers" / "prod" / "compose.yaml"


def _request_url(base_url: str, token: str) -> tuple[str, str]:
    parts = urlsplit(base_url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("URL must be an HTTPS URL without embedded credentials")
    path = f"{parts.path.rstrip('/')}/.filomesa-peer-check-{token}"
    return urlunsplit((parts.scheme, parts.netloc, path, "", "")), path


def _parse_peer(log_line: str, request_path: str) -> str | None:
    line = log_line.strip()
    if "|" in line:
        service, _, line = line.partition("|")
        service_name = service.strip()
        replica_suffix = service_name.removeprefix("phase-gateway-")
        if service_name != "phase-gateway" and not (
            service_name.startswith("phase-gateway-") and replica_suffix.isdecimal()
        ):
            return None
        line = line.strip()
    if line.startswith("INFO:     "):
        line = line.removeprefix("INFO:     ")
    raw_address, separator, access = line.partition(' - "')
    if not separator:
        return None
    request, separator, status = access.partition('" ')
    request_parts = request.split(" ")
    if (
        not separator
        or len(request_parts) != 3
        or not request_parts[0].isalpha()
        or not request_parts[0].isupper()
        or request_parts[1] != request_path
        or not request_parts[2].startswith("HTTP/")
        or not status[:3].isdecimal()
    ):
        return None
    raw_peer, separator, raw_port = raw_address.rpartition(":")
    if not separator or not raw_port.isdecimal() or not 1 <= int(raw_port) <= 65535:
        return None
    if raw_peer.startswith("[") and raw_peer.endswith("]"):
        raw_peer = raw_peer[1:-1]
    try:
        return str(ipaddress.ip_address(raw_peer))
    except ValueError:
        return None


def _compose_command(runtime: str) -> list[str]:
    if runtime not in {"docker", "podman"}:
        raise ValueError("Runtime must be docker or podman")
    return [runtime, "compose", "-p", "filomesa", "-f", str(_PRODUCTION_COMPOSE_FILE)]


def _watch_logs(runtime: str, request_path: str, timeout: float) -> set[str]:
    command = [*_compose_command(runtime), "logs", "--no-log-prefix", "--since"]
    command.append(datetime.now(UTC).isoformat())
    command.append("phase-gateway")
    deadline = time.monotonic() + timeout
    peers: set[str] = set()
    last_new_peer_at: float | None = None

    while (remaining := deadline - time.monotonic()) > 0:
        result: subprocess.CompletedProcess[str] | None = None
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=min(remaining, 1), check=False)
            output = result.stdout + result.stderr
        except subprocess.TimeoutExpired as error:
            output_value = error.stdout or ""
            error_value = error.stderr or ""
            output = "\n".join(
                value.decode() if isinstance(value, bytes) else value for value in (output_value, error_value)
            )

        if result is not None and result.returncode != 0:
            detail = output.strip() or f"exit status {result.returncode}"
            raise RuntimeError(f"Compose log command failed: {detail}")

        new_peers = {peer for line in output.splitlines() if (peer := _parse_peer(line, request_path)) is not None}
        if new_peers - peers:
            last_new_peer_at = time.monotonic()
            peers.update(new_peers)
        if last_new_peer_at is not None and time.monotonic() - last_new_peer_at >= 1:
            return peers
        time.sleep(min(0.25, max(0, deadline - time.monotonic())))
    return peers


def _apply_command(runtime: str, peer: str, port: int, bind_address: str) -> str:
    values = [
        f"FILOMESA_PROXY_PEER={shlex.quote(peer)}",
        f"FILOMESA_PORT={shlex.quote(str(port))}",
        f"FILOMESA_BIND_ADDRESS={shlex.quote(bind_address)}",
    ]
    compose = [*_compose_command(runtime), "up", "-d"]
    return " ".join([*values, shlex.join(compose)])


def _manual_command(runtime: str) -> str:
    return shlex.join([*_compose_command(runtime), "logs", "--follow", "phase-gateway"])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Find the HTTPS proxy peer from phase-gateway access logs.")
    parser.add_argument("--runtime", required=True, choices=("docker", "podman"))
    parser.add_argument("--url", required=True, help="HTTPS URL of the published FiloMesa service")
    parser.add_argument("--port", required=True, type=int, help="Host port used by the Compose service")
    parser.add_argument("--bind-address", required=True, help="Host bind address used by Compose")
    parser.add_argument("--timeout", type=float, default=120, help="Seconds to wait for the request (default: 120)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 1 <= args.port <= 65535 or args.timeout <= 0:
        print("Port and timeout must be positive valid values.", file=sys.stderr)
        return 2
    token = uuid.uuid4().hex
    try:
        request_url, request_path = _request_url(args.url, token)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2

    print(f"Open this URL once in a browser on the intended HTTPS route:\n{request_url}", flush=True)
    print(f"Waiting up to {args.timeout:g}s for its gateway access log...", flush=True)
    try:
        peers = _watch_logs(args.runtime, request_path, args.timeout)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Could not read Compose logs: {error}", file=sys.stderr)
        print(f"Manual fallback: {_manual_command(args.runtime)}")
        return 1

    if len(peers) != 1:
        reason = "No matching request was found" if not peers else "The request was observed from multiple peers"
        print(f"{reason}; no peer or apply command was selected.")
        print(f"Manual fallback: {_manual_command(args.runtime)}")
        return 1

    peer = next(iter(peers))
    print(f"Observed proxy peer: {peer}")
    if input("Use this peer in the Compose command? [y/N] ").strip().lower() != "y":
        print("Peer not accepted; no apply command was produced.")
        return 1
    print("Run this command to apply the peer and host binding:")
    print(_apply_command(args.runtime, peer, args.port, args.bind_address))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
