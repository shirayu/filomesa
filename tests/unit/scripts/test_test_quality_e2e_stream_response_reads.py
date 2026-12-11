"""Tests for the E2E stream response read checker."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.test_quality.e2e_stream_response_reads import run_check


def _write_test(tmp_path: Path, source: str) -> Path:
    test_dir = tmp_path / "tests" / "e2e"
    test_dir.mkdir(parents=True)
    path = test_dir / "test_stream.py"
    path.write_text(source.strip(), encoding="utf-8")
    return path


def test_rejects_finished_and_unapproved_stream_body_reads(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
from playwright.sync_api import Response

def test_stream(response: Response):
    response.finished()
    response.text()
""",
    )

    violations = run_check(root=tmp_path)

    assert len(violations) == 2
    assert "finished()" in violations[0].message
    assert "active Playwright stream" in violations[1].message


def test_allows_explicit_terminal_metadata_parser(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
from playwright.sync_api import Response

def parse_terminal_metadata(response: Response):  # lint: allow-e2e-stream-body-read - parses terminal SSE metadata
    return response.text()
""",
    )

    assert run_check(root=tmp_path) == []


def test_ignores_finite_api_response_body_reads(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
def test_api(page):
    response = page.request.get("/health")
    assert response.ok, response.text()
""",
    )

    assert run_check(root=tmp_path) == []
