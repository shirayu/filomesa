"""Tests for scripts/tools/tailscale_https_url.py."""

from __future__ import annotations

import io
import json

import pytest

from scripts.tools import tailscale_https_url


def _run(monkeypatch: pytest.MonkeyPatch, stdin: str) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    return tailscale_https_url.main(["--port", "8443"])


def test_prints_url_from_self_dns_name(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(monkeypatch, json.dumps({"Self": {"DNSName": "host.tailnet.test."}})) == 0
    assert capsys.readouterr().out == "https://host.tailnet.test:8443\n"


@pytest.mark.parametrize(
    "payload",
    [[], {}, {"Self": None}, {"Self": []}, {"Self": {}}, {"Self": {"DNSName": 1}}],
)
def test_rejects_unexpected_status_shapes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], payload: object
) -> None:
    assert _run(monkeypatch, json.dumps(payload)) == 1
    assert "expected Self.DNSName to be a string" in capsys.readouterr().err


def test_rejects_empty_dns_name(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(monkeypatch, json.dumps({"Self": {"DNSName": "."}})) == 1
    assert "did not report" in capsys.readouterr().err


def test_rejects_invalid_json(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(monkeypatch, "not json") == 1
    assert "Could not read Tailscale status" in capsys.readouterr().err
