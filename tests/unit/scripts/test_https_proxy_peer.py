"""Tests for the HTTPS gateway peer command's log and shell contracts."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import scripts.tools.https_proxy_peer as peer_command

_PRODUCTION_COMPOSE_FILE = str(Path(__file__).resolve().parents[3] / "containers" / "prod" / "compose.yaml")


def test_parse_podman_uvicorn_access_log_with_unique_path() -> None:
    line = '192.168.10.158:49220 - "GET /.filomesa-peer-check-abc HTTP/1.1" 200'

    assert peer_command._parse_peer(line, "/.filomesa-peer-check-abc") == "192.168.10.158"


def test_parse_docker_compose_access_log_with_unique_path() -> None:
    line = 'phase-gateway  | 192.168.10.158:49220 - "GET /.filomesa-peer-check-abc HTTP/1.1" 200 OK'

    assert peer_command._parse_peer(line, "/.filomesa-peer-check-abc") == "192.168.10.158"


def test_parse_podman_compose_uvicorn_access_log_with_unique_path() -> None:
    line = 'INFO:     127.0.0.1:39090 - "GET /.filomesa-peer-check-abc HTTP/1.1" 200 OK'

    assert peer_command._parse_peer(line, "/.filomesa-peer-check-abc") == "127.0.0.1"


def test_parse_ignores_unrelated_paths_and_unknown_log_formats() -> None:
    assert (
        peer_command._parse_peer(
            '192.168.10.158:49220 - "GET /health HTTP/1.1" 200',
            "/.filomesa-peer-check-abc",
        )
        is None
    )
    assert (
        peer_command._parse_peer(
            'client=192.168.10.158 request="GET /.filomesa-peer-check-abc"',
            "/.filomesa-peer-check-abc",
        )
        is None
    )
    assert (
        peer_command._parse_peer(
            'phase-gateway-sidecar  | INFO:     192.168.10.158:49220 - "GET /.filomesa-peer-check-abc HTTP/1.1" 200 OK',
            "/.filomesa-peer-check-abc",
        )
        is None
    )


def test_watch_logs_polls_without_compose_prefix_until_request_is_seen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 0.0
    commands: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                'INFO:     127.0.0.1:39090 - "GET /.filomesa-peer-check-abc HTTP/1.1" 200 OK\n'
                if len(commands) > 1
                else ""
            ),
            stderr="",
        )

    def fake_monotonic() -> float:
        return now

    def fake_sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    monkeypatch.setattr(peer_command.subprocess, "run", fake_run)
    monkeypatch.setattr(peer_command.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(peer_command.time, "sleep", fake_sleep)

    assert peer_command._watch_logs("podman", "/.filomesa-peer-check-abc", 10) == {"127.0.0.1"}
    assert len(commands) > 1
    assert commands[0][:9] == [
        "podman",
        "compose",
        "-p",
        "filomesa",
        "-f",
        _PRODUCTION_COMPOSE_FILE,
        "logs",
        "--no-log-prefix",
        "--since",
    ]
    assert commands[0][-1] == "phase-gateway"


def test_request_url_requires_https_and_keeps_route_prefix() -> None:
    assert peer_command._request_url("https://filomesa.example/base/", "fixed") == (
        "https://filomesa.example/base/.filomesa-peer-check-fixed",
        "/base/.filomesa-peer-check-fixed",
    )

    try:
        peer_command._request_url("http://filomesa.example", "fixed")
    except ValueError as error:
        assert "HTTPS" in str(error)
    else:
        raise AssertionError("HTTP URL must be rejected")


def test_apply_command_has_fixed_env_contract_and_shell_quoting() -> None:
    assert peer_command._apply_command("docker", "192.168.10.158", 26100, "127.0.0.1") == (
        "FILOMESA_PROXY_PEER=192.168.10.158 FILOMESA_PORT=26100 FILOMESA_BIND_ADDRESS=127.0.0.1 "
        f"docker compose -p filomesa -f {_PRODUCTION_COMPOSE_FILE} up -d"
    )
    assert peer_command._apply_command("podman", "192.168.10.158", 26100, "127.0.0.1; touch nope") == (
        "FILOMESA_PROXY_PEER=192.168.10.158 FILOMESA_PORT=26100 "
        f"FILOMESA_BIND_ADDRESS='127.0.0.1; touch nope' podman compose -p filomesa -f {_PRODUCTION_COMPOSE_FILE} up -d"
    )


def test_main_only_prints_apply_command_after_explicit_acceptance(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_watch_logs(_runtime: str, _path: str, _timeout: float) -> set[str]:
        return {"192.168.10.158"}

    def reject_peer(_prompt: str) -> str:
        return "n"

    monkeypatch.setattr(peer_command, "_watch_logs", fake_watch_logs)
    monkeypatch.setattr("builtins.input", reject_peer)

    result = peer_command.main(
        ["--runtime", "docker", "--url", "https://filomesa.example", "--port", "26100", "--bind-address", "127.0.0.1"]
    )

    output = capsys.readouterr().out
    assert result == 1
    assert "Observed proxy peer: 192.168.10.158" in output
    assert "no apply command was produced" in output
    assert "FILOMESA_PROXY_PEER=" not in output


def test_main_fails_closed_for_multiple_peers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_watch_logs(_runtime: str, _path: str, _timeout: float) -> set[str]:
        return {"192.168.10.158", "192.168.10.159"}

    monkeypatch.setattr(peer_command, "_watch_logs", fake_watch_logs)

    result = peer_command.main(
        ["--runtime", "podman", "--url", "https://filomesa.example", "--port", "26100", "--bind-address", "127.0.0.1"]
    )

    output = capsys.readouterr().out
    assert result == 1
    assert "multiple peers" in output
    assert "Observed proxy peer" not in output
    assert "FILOMESA_PROXY_PEER=" not in output


def test_main_fails_closed_when_request_times_out(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_request(_runtime: str, _path: str, _timeout: float) -> set[str]:
        return set()

    monkeypatch.setattr(peer_command, "_watch_logs", no_request)

    result = peer_command.main(
        ["--runtime", "docker", "--url", "https://filomesa.example", "--port", "26100", "--bind-address", "127.0.0.1"]
    )

    output = capsys.readouterr().out
    assert result == 1
    assert "No matching request was found" in output
    assert (
        f"Manual fallback: docker compose -p filomesa -f {_PRODUCTION_COMPOSE_FILE} logs --follow phase-gateway"
        in output
    )
    assert "FILOMESA_PROXY_PEER=" not in output
