"""Regression tests for the live Python cast policy and extractor contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lint.py.repo.check_python_cast_policy import run_check as run_policy_check
from scripts.packages.cast_inventory.python_inventory import (
    EXTRACTOR_CATEGORY_CONTRACTS,
    Category,
    Disposition,
    ExtractorCategoryContract,
    Site,
    extract_python_sites,
)
from scripts.packages.cast_inventory.python_policy import (
    PYTHON_POLICY,
    validate_python_live_policy_rules,
    validate_python_policy_rules,
)
from scripts.packages.cast_inventory.python_policy_expectations import PYTHON_POLICY_EXPECTATIONS
from scripts.packages.test_quality.repo_root import repo_root

SEMANTIC_POLICY_CONTRACT_CAST_IDS = frozenset(
    {
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_delete_contract_path|375514392f09907e|0",
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_schema_property_paths|375514392f09907e|0",
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_schema_property_paths|58792b99e7b4bd4b2|0",
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_schema_property_paths|7111a2a67b6832b2|0",
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_schema_property_paths|89599fd24abe3280|0",
        "python|tests/unit/scripts/test_semantic_types_policy_contract.py|_schema_property_paths|e771d5a1c02ce218|0",
    }
)

EXTRACTOR_SOURCE_FIXTURES = {
    "filomesa/production.py": (
        "from typing import cast as direct_cast\n"
        "import typing as typing_module\n"
        "\n"
        "direct = direct_cast(str, value)\n"
        "qualified = typing_module.cast(str, value)\n"
        "def local():\n"
        "    from typing import cast\n"
        "    return cast(str, value)\n"
        "def shadowed(cast):\n"
        "    return cast(str, value)\n"
        "def ambiguous(flag):\n"
        "    if flag:\n"
        "        from typing import cast as maybe\n"
        "    else:\n"
        "        from typing_extensions import cast as maybe\n"
        "    return maybe(str, value)\n"
    ),
    "filomesa/infrastructure/database/repository.py": (
        "from typing import cast\n"
        "def read(row, result):\n"
        "    raw = cast(str, row['value'])\n"
        "    scalar = cast(str, result)\n"
        "    return raw, scalar\n"
    ),
    "filomesa/domain/validators.py": (
        "from typing import cast\ndef model_validator_case(value):\n    return cast(str, value)\n"
    ),
    "tests/semantic_test.py": (
        "from typing import cast\ndef test_revision(value):\n    return cast(SessionRevision, value)\n"
    ),
    "tests/protocol_test.py": (
        "from typing import cast\ndef test_protocol(value):\n    return cast(Repository, value)\n"
    ),
    "filomesa/singleton.py": (
        "from typing import cast\ndef singleton(value):\n    return cast(Service, _get_state_singleton(value))\n"
    ),
    "filomesa/payload.py": (
        "from typing import cast\ndef payload(value):\n    return cast(dict[str, object], payload_value)\n"
    ),
    "scripts/tooling.py": ("from typing import cast\ndef tooling(value):\n    return cast(str, value)\n"),
    "tests/plain_test.py": ("from typing import cast\ndef test_plain(value):\n    return cast(str, value)\n"),
}

EXPECTED_EXTRACTOR_CASES = (
    "filomesa/domain/validators.py|model_validator_case|str|binding=direct; callee=cast|"
    "pydantic_validator|allowed|CAST-INVENTORY",
    "filomesa/infrastructure/database/repository.py|read|str|binding=direct; callee=cast|"
    "raw_row|allowed|CAST-INVENTORY",
    "filomesa/infrastructure/database/repository.py|read|str|binding=direct; callee=cast|"
    "sqlalchemy|allowed|CAST-INVENTORY",
    "filomesa/payload.py|payload|dict[str, object]|binding=direct; callee=cast|external_json|allowed|CAST-INVENTORY",
    "filomesa/production.py|<module>|str|binding=qualified; callee=typing_module.cast|"
    "production_narrowing|forbidden|PY-PROD-NARROW",
    "filomesa/production.py|<module>|str|binding=direct; callee=direct_cast|"
    "production_narrowing|forbidden|PY-PROD-NARROW",
    "filomesa/production.py|ambiguous|str|binding=unresolved; callee=maybe|unresolved|allowed|CAST-INVENTORY",
    "filomesa/production.py|local|str|binding=direct; callee=cast|production_narrowing|forbidden|PY-PROD-NARROW",
    "filomesa/singleton.py|singleton|Service|binding=direct; callee=cast|di_singleton|forbidden|PY-DI-GENERIC",
    "scripts/tooling.py|tooling|str|binding=direct; callee=cast|script_tooling|allowed|CAST-INVENTORY",
    "tests/plain_test.py|test_plain|str|binding=direct; callee=cast|test_narrowing|forbidden|PY-TEST-NARROW",
    "tests/protocol_test.py|test_protocol|Repository|binding=direct; callee=cast|"
    "protocol_double|forbidden|PY-PROTOCOL-DOUBLE",
    "tests/semantic_test.py|test_revision|SessionRevision|binding=direct; callee=cast|"
    "semantic_test|forbidden|PY-SEM-MIGRATION",
)


def _write_extractor_fixtures(root: Path, sources: dict[str, str]) -> None:
    for relative_path, source in sources.items():
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")


def _extractor_case(row: Site) -> str:
    return "|".join(
        (
            row.path,
            row.enclosing_declaration,
            row.target,
            row.provenance,
            row.category.value,
            row.disposition.value,
            row.owner_item,
        )
    )


def test_python_policy_checks_live_source_and_has_no_inventory_dependency() -> None:
    assert run_policy_check(repo_root()) == []


def test_python_policy_rejects_a_reintroduced_forbidden_row(tmp_path: Path) -> None:
    source = tmp_path / "filomesa" / "reintroduced.py"
    source.parent.mkdir(parents=True)
    source.write_text("from typing import cast\nvalue = cast(str, object())\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts").mkdir()

    issues = run_policy_check(tmp_path)

    assert any("Python policy rejects forbidden category" in issue for issue in issues)


def test_python_extractor_category_contract_matches_independent_expectations() -> None:
    actual = tuple(
        (category.value, contract.owner_item, contract.disposition.value)
        for category, contract in EXTRACTOR_CATEGORY_CONTRACTS
    )

    assert actual == tuple(expectation[:3] for expectation in PYTHON_POLICY_EXPECTATIONS)
    assert validate_python_policy_rules(PYTHON_POLICY) == []


@pytest.mark.parametrize(
    ("category", "field"),
    tuple(
        (category, field) for category, _, _, _ in PYTHON_POLICY_EXPECTATIONS for field in ("owner_item", "disposition")
    ),
)
def test_python_policy_rejects_each_extractor_mapping_mutation(category: str, field: str) -> None:
    contracts = list(EXTRACTOR_CATEGORY_CONTRACTS)
    index = next(index for index, (candidate, _) in enumerate(contracts) if candidate.value == category)
    current_category, current_contract = contracts[index]
    mutated_contract = (
        ExtractorCategoryContract(owner_item="MUTATED-OWNER", disposition=current_contract.disposition)
        if field == "owner_item"
        else ExtractorCategoryContract(
            owner_item=current_contract.owner_item,
            disposition=Disposition.ALLOWED
            if current_contract.disposition is Disposition.FORBIDDEN
            else Disposition.FORBIDDEN,
        )
    )
    contracts[index] = (current_category, mutated_contract)

    issues = validate_python_live_policy_rules(PYTHON_POLICY, extractor_contracts=contracts)

    assert any(f"Python extractor and policy mismatch for {category}" in issue for issue in issues)


def test_python_policy_rejects_malformed_extractor_category_contract() -> None:
    missing = EXTRACTOR_CATEGORY_CONTRACTS[:-1]
    duplicate = (*EXTRACTOR_CATEGORY_CONTRACTS, EXTRACTOR_CATEGORY_CONTRACTS[0])
    unknown = (("unknown", EXTRACTOR_CATEGORY_CONTRACTS[0][1]), *EXTRACTOR_CATEGORY_CONTRACTS[1:])
    malformed = ((EXTRACTOR_CATEGORY_CONTRACTS[0][0], object()), *EXTRACTOR_CATEGORY_CONTRACTS[1:])

    assert any(
        "missing categories" in issue
        for issue in validate_python_live_policy_rules(PYTHON_POLICY, extractor_contracts=missing)
    )
    assert any(
        "duplicate categories" in issue
        for issue in validate_python_live_policy_rules(PYTHON_POLICY, extractor_contracts=duplicate)
    )
    assert any(
        "unknown categories" in issue
        for issue in validate_python_live_policy_rules(PYTHON_POLICY, extractor_contracts=unknown)
    )
    assert any(
        "malformed row" in issue
        for issue in validate_python_live_policy_rules(PYTHON_POLICY, extractor_contracts=malformed)
    )


def test_semantic_policy_contract_helpers_do_not_reintroduce_reviewed_cast_ids() -> None:
    live_ids = {row.id for row in extract_python_sites(repo_root())}

    assert not live_ids & SEMANTIC_POLICY_CONTRACT_CAST_IDS


def test_literal_source_fixture_covers_extractor_binding_and_classification_contract(tmp_path: Path) -> None:
    _write_extractor_fixtures(tmp_path, EXTRACTOR_SOURCE_FIXTURES)

    actual = tuple(_extractor_case(row) for row in extract_python_sites(tmp_path))

    assert actual == EXPECTED_EXTRACTOR_CASES


def test_literal_source_mutation_is_detected_by_the_live_extractor(tmp_path: Path) -> None:
    mutated_sources = dict(EXTRACTOR_SOURCE_FIXTURES)
    mutated_sources["filomesa/production.py"] = mutated_sources["filomesa/production.py"].replace(
        "import typing as typing_module\n",
        "import typing as typing_module\nfrom typing import cast\n",
    )
    mutated_sources["filomesa/production.py"] += "reintroduced = cast(int, value)\n"
    _write_extractor_fixtures(tmp_path, mutated_sources)

    actual = tuple(_extractor_case(row) for row in extract_python_sites(tmp_path))

    assert actual != EXPECTED_EXTRACTOR_CASES
    assert any(
        case
        == (
            "filomesa/production.py|<module>|int|binding=direct; callee=cast|"
            "production_narrowing|forbidden|PY-PROD-NARROW"
        )
        for case in actual
    )


def test_binding_inventory_covers_direct_alias_qualified_local_and_shadowed_calls(tmp_path: Path) -> None:
    source = (
        "from typing import cast as direct_cast\n"
        "from typing import cast\n"
        "import typing as typing_module\n"
        "direct = direct_cast(int, '1')\n"
        "qualified = typing_module.cast(int, '1')\n"
        "def local():\n"
        "    from typing import cast\n"
        "    return cast(int, '1')\n"
        "def shadowed(cast):\n"
        "    return cast(int, '1')\n"
        "def ambiguous(flag):\n"
        "    if flag:\n"
        "        from typing import cast as maybe\n"
        "    else:\n"
        "        from typing_extensions import cast as maybe\n"
        "    return maybe(int, '1')\n"
    )
    source_path = tmp_path / "filomesa" / "bindings.py"
    source_path.parent.mkdir(parents=True)
    source_path.write_text(source, encoding="utf-8")
    rows = extract_python_sites(tmp_path)

    assert sorted((row.provenance, row.category.value) for row in rows) == sorted(
        [
            ("binding=direct; callee=direct_cast", Category.PRODUCTION_NARROWING.value),
            ("binding=qualified; callee=typing_module.cast", Category.PRODUCTION_NARROWING.value),
            ("binding=direct; callee=cast", Category.PRODUCTION_NARROWING.value),
            ("binding=unresolved; callee=cast", Category.UNRESOLVED.value),
            ("binding=unresolved; callee=maybe", Category.UNRESOLVED.value),
        ]
    )
