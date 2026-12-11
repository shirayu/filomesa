from pathlib import Path

from scripts.lint.py.repo.check_comment_exemption_ownership import run_check


def test_registered_comment_exemption_consumers_use_shared_adapters() -> None:
    assert run_check(Path(".")) == []


def _write(root: Path, relative_path: str, text: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_config(root: Path, manifest_consumers: str, inventory_consumers: str) -> None:
    _write(
        root,
        "config/lint/comment-exemption-owners.json",
        f'{{"schema_version": 1, "consumers": [{manifest_consumers}]}}',
    )
    _write(
        root,
        "config/lint/comment-exemption-migration-inventory.json",
        f'{{"schema_version": 1, "consumers": [{inventory_consumers}]}}',
    )
    _write(root, "config/lint/comment-exemption-fixtures.json", '{"accepted": [], "rejected": []}')
    _write(root, "scripts/packages/test_quality/exemption.py", "")
    _write(root, "scripts/packages/test_quality/exemption.ts", "")


def test_fails_when_inventory_consumer_is_missing_from_manifest(tmp_path: Path) -> None:
    row = (
        '{"source": "scripts/lint/py/repo/check_other.py", "language": "python", '
        '"adapter": "scripts.packages.test_quality.exemption", "directives": ["other-exempt"]}'
    )
    _write_config(tmp_path, row, '"scripts/lint/py/repo/check_owned.py"')
    _write(tmp_path, "scripts/lint/py/repo/check_other.py", "from scripts.packages.test_quality.exemption import x\n")
    _write(tmp_path, "scripts/lint/py/repo/check_owned.py", "from scripts.packages.test_quality.exemption import x\n")

    issues = run_check(tmp_path)

    assert any("inventory consumer missing from manifest" in issue for issue in issues)


def test_fails_when_registered_consumer_keeps_its_own_parser(tmp_path: Path) -> None:
    row = (
        '{"source": "scripts/lint/ts/repo/check-owned.ts", "language": "typescript", '
        '"adapter": "scripts/packages/test_quality/exemption", "directives": ["owned-exempt"]}'
    )
    _write_config(tmp_path, row, '"scripts/lint/ts/repo/check-owned.ts"')
    _write(
        tmp_path,
        "scripts/lint/ts/repo/check-owned.ts",
        'import { has_typescript_exemption } from "../../../packages/test_quality/exemption";\n'
        "const EXEMPTION_PATTERN = 'lint: owned-exempt -';\n"
        "void has_typescript_exemption;\n",
    )

    issues = run_check(tmp_path)

    assert any("must not implement its own exemption parser" in issue for issue in issues)


def test_fails_when_owned_directive_literal_appears_outside_registered_sources(tmp_path: Path) -> None:
    row = (
        '{"source": "scripts/lint/ts/repo/check-owned.ts", "language": "typescript", '
        '"adapter": "scripts/packages/test_quality/exemption", "directives": ["owned-exempt"]}'
    )
    _write_config(tmp_path, row, '"scripts/lint/ts/repo/check-owned.ts"')
    _write(
        tmp_path,
        "scripts/lint/ts/repo/check-owned.ts",
        'import { has_typescript_exemption } from "../../../packages/test_quality/exemption";\n',
    )
    _write(tmp_path, "scripts/lint/ts/repo/check-other.ts", "const marker = 'lint: owned-exempt - reason';\n")

    issues = run_check(tmp_path)

    assert any("contains unowned directive owned-exempt" in issue for issue in issues)
