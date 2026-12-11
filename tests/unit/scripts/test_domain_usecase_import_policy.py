"""Independent examples for the domain/use-case dependency allowlist."""

from pathlib import Path

from scripts.packages.architecture_checker.third_party_import_policy import check_domain_usecase_imports

CHAT_PARAMS = Path("domain/value_objects/chat_params.py")


def _write(root: Path, relative: str, source: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source)


def test_pydantic_packages_are_allowed_but_transport_and_unreviewed_packages_are_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "domain/allowed.py", "import pydantic\nfrom pydantic_core import ValidationError\n")
    _write(
        tmp_path,
        "usecase/forbidden.py",
        "import openai\nimport httpx2\nfrom fastapi import status\nimport unreviewed_sdk\nimport scripts\n",
    )

    issues = check_domain_usecase_imports(tmp_path)

    assert [(issue.package, issue.line) for issue in issues] == [
        ("openai", 1),
        ("httpx2", 2),
        ("fastapi", 3),
        ("unreviewed_sdk", 4),
        ("scripts", 5),
    ]


def test_chat_params_may_import_openai_types_only(tmp_path: Path) -> None:
    _write(
        tmp_path,
        str(CHAT_PARAMS),
        "from openai.types.chat import ChatCompletionAudioParam\n"
        "from openai.types import Model\n"
        "import openai\n"
        "from openai.resources import chat\n"
        "from openai.typesx import other\n",
    )

    issues = check_domain_usecase_imports(tmp_path)

    assert [(issue.package, issue.line) for issue in issues] == [
        ("openai", 3),
        ("openai.resources", 4),
        ("openai.typesx", 5),
    ]


def test_openai_types_exception_does_not_extend_to_other_files(tmp_path: Path) -> None:
    _write(tmp_path, "domain/value_objects/other.py", "from openai.types import Model\n")
    _write(tmp_path, "usecase/chat/chat_params.py", "from openai.types import Model\n")

    issues = check_domain_usecase_imports(tmp_path)

    assert sorted(issue.path.relative_to(tmp_path).as_posix() for issue in issues) == [
        "domain/value_objects/other.py",
        "usecase/chat/chat_params.py",
    ]


def test_unparsable_source_is_reported_instead_of_skipped(tmp_path: Path) -> None:
    _write(tmp_path, "domain/broken.py", "import openai\ndef broken(:\n")

    issues = check_domain_usecase_imports(tmp_path)

    assert [(issue.package, issue.path.name) for issue in issues] == [("<unparsable>", "broken.py")]
