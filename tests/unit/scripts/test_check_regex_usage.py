from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.lint.py.architecture.check_regex_usage import run_check


def _write_policy(
    root: Path,
    counts: dict[str, int],
    disposition: str = "migration-pending",
    *,
    source_locator: str = "filomesa/sample.py",
    owner: str = "fixture-owner",
    source_of_truth: str = "fixture-source",
    generator: str = "none",
) -> None:
    policy = root / "config" / "policy" / "regex-usage.json"
    policy.parent.mkdir(parents=True)
    policy.write_text(
        json.dumps(
            {
                "version": 1,
                "rows": [
                    {
                        "id": "fixture.backend",
                        "source_locator": source_locator,
                        "scope": "backend",
                        "construct": "python-ast-candidate-set",
                        "candidate_counts": counts,
                        "disposition": disposition,
                        "owner": owner,
                        "source_of_truth": source_of_truth,
                        "generator": generator,
                        "consumer": "fixture-consumer",
                        "proof": (
                            "tests/unit/scripts/test_check_regex_usage.py"
                            if disposition.endswith("exception")
                            else "fixture-test"
                        ),
                        "status": "active",
                        "introduced_by": "01-01",
                        "expiry_or_follow_up": "01-02",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def test_detects_aliases_and_schema_patterns_but_ignores_strings_and_comments(tmp_path: Path) -> None:
    target = tmp_path / "filomesa" / "sample.py"
    target.parent.mkdir()
    target.write_text(
        """
import re as regex_module
from re import search as find_text

# re.compile('comment')
literal = "re.search('string')"
regex_module.compile("x")
find_text("x", "x")

class Model:
    value = Field(pattern="^[a-z]+$")
""",
        encoding="utf-8",
    )
    _write_policy(
        tmp_path,
        {"python-re-import": 2, "python-re-api": 2, "python-schema-pattern": 1},
    )

    issues = run_check(tmp_path, "backend")

    assert len(issues) == 1
    assert issues[0].severity == "warning"
    assert "migration-pending" in issues[0].message


def test_unregistered_candidate_is_an_error(tmp_path: Path) -> None:
    target = tmp_path / "filomesa" / "sample.py"
    target.parent.mkdir()
    target.write_text("import re\nvalue = re.search('x', text)\n", encoding="utf-8")
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "backend")

    assert any(issue.severity == "error" and "baseline drift" in issue.message for issue in issues)


def test_non_production_candidates_are_errors(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text("import re\nvalue = re.search('x', text)\n", encoding="utf-8")
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert len(issues) == 2
    assert all(issue.severity == "error" for issue in issues)


def test_non_production_bare_import_with_no_usage_is_not_warned(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text("import re\n", encoding="utf-8")
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert issues == []


def test_non_production_schema_pattern_is_not_warned(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text('class Model:\n    value = Field(pattern="^[a-z]+$")\n', encoding="utf-8")
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert issues == []


def test_non_production_playwright_regex_assertion_is_not_warned(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text(
        "import re\n"
        "from playwright.sync_api import expect\n"
        "URL_RE = re.compile(r'/chat/[0-9a-f-]{36}$')\n"
        "def test_x(page):\n"
        "    expect(page).to_have_url(URL_RE)\n"
        "    expect(page).to_have_url(re.compile(r'/chat$'))\n",
        encoding="utf-8",
    )
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert issues == []


def test_non_production_playwright_network_url_match_is_not_warned(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text(
        "import re\n"
        "def handler(response):\n"
        "    return re.search(r'/api/sessions/.+/messages', response.url) is not None\n",
        encoding="utf-8",
    )
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert issues == []


def test_non_production_marker_comment_exempts_candidate(tmp_path: Path) -> None:
    target = tmp_path / "tests" / "sample.py"
    target.parent.mkdir()
    target.write_text(
        "import re\n# regex: justified - matches a stable CLI output format\nvalue = re.search('x', text)\n",
        encoding="utf-8",
    )
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "non-production")

    assert issues == []


def test_stale_production_row_is_an_error(tmp_path: Path) -> None:
    _write_policy(tmp_path, {"python-re-import": 1})

    issues = run_check(tmp_path, "backend")

    assert len(issues) == 1
    assert issues[0].severity == "error"
    assert "stale" in issues[0].message


def test_rejects_exception_whose_owner_does_not_match_its_source_contract(tmp_path: Path) -> None:
    target = tmp_path / "filomesa" / "domain" / "value_objects" / "workflow_definition_models.py"
    target.parent.mkdir(parents=True)
    target.write_text("import re\nvalue = re.search('x', text)\n", encoding="utf-8")
    _write_policy(
        tmp_path,
        {"python-re-import": 1, "python-re-api": 1},
        "public-contract-exception",
        source_locator="filomesa/domain/value_objects/workflow_definition_models.py",
        owner="unreviewed-owner",
        source_of_truth="filomesa/domain/value_objects/workflow_definition_models.py",
        generator="workflow type generator",
    )

    issues = run_check(tmp_path, "backend")

    assert any(issue.severity == "error" and "source contract" in issue.message for issue in issues)


def test_rejects_unknown_analysis_exception_source(tmp_path: Path) -> None:
    target = tmp_path / "filomesa" / "unknown.py"
    target.parent.mkdir(parents=True)
    target.write_text("import re\n", encoding="utf-8")
    _write_policy(
        tmp_path,
        {"python-re-import": 1},
        "analysis-implementation-exception",
        source_locator="filomesa/unknown.py",
        owner="unreviewed-owner",
        source_of_truth="fixture-source",
        generator="none",
    )

    issues = run_check(tmp_path, "backend")

    assert any(issue.severity == "error" and "source is not covered" in issue.message for issue in issues)


@pytest.mark.parametrize(
    ("field", "value"),
    [("scope", []), ("disposition", []), ("expiry_or_follow_up", []), ("candidate_counts", [])],
)
def test_malformed_policy_row_returns_structured_error(tmp_path: Path, field: str, value: object) -> None:
    target = tmp_path / "filomesa" / "sample.py"
    target.parent.mkdir(parents=True)
    target.write_text("import re\n", encoding="utf-8")
    _write_policy(tmp_path, {"python-re-import": 1})
    policy_path = tmp_path / "config" / "policy" / "regex-usage.json"
    payload = json.loads(policy_path.read_text(encoding="utf-8"))
    payload["rows"][0][field] = value
    policy_path.write_text(json.dumps(payload), encoding="utf-8")

    issues = run_check(tmp_path, "backend")

    assert issues
    assert all(issue.severity == "error" for issue in issues)
