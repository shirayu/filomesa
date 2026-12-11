"""Tests for scripts.check_provider_contract_tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from scripts.lint.py.providers.check_provider_contract_tests import (
    _collect_contract_test_classes,
    _collect_provider_classes,
    main,
)


def _write_provider_file(path: Path, class_name: str, base: str = "LLMProviderInterface") -> None:
    path.write_text(
        f"class {class_name}({base}):\n    pass\n",
        encoding="utf-8",
    )


def _write_contract_test_file(path: Path, class_name: str, has_test: bool = True) -> None:
    if has_test:
        body = (
            "    def test_stalled_stream(self): pass\n    def test_cancelled_consumer_waits_for_close_ack(self): pass\n"
        )
    else:
        body = "    pass\n"
    path.write_text(f"class {class_name}:\n{body}", encoding="utf-8")


class TestCollectProviderClasses:
    def test_detects_class_inheriting_from_interface(self, tmp_path: Path) -> None:
        _write_provider_file(tmp_path / "my_provider.py", "MyProvider")
        result = _collect_provider_classes(tmp_path)
        assert "MyProvider" in result

    def test_ignores_class_with_different_base(self, tmp_path: Path) -> None:
        _write_provider_file(tmp_path / "other.py", "OtherClass", base="object")
        result = _collect_provider_classes(tmp_path)
        assert result == []

    def test_detects_attribute_base(self, tmp_path: Path) -> None:
        (tmp_path / "provider.py").write_text(
            "class MyProvider(module.LLMProviderInterface):\n    pass\n",
            encoding="utf-8",
        )
        result = _collect_provider_classes(tmp_path)
        assert "MyProvider" in result

    def test_skips_unreadable_file(self, tmp_path: Path) -> None:
        p = tmp_path / "broken.py"
        p.write_text("def (:\n", encoding="utf-8")
        result = _collect_provider_classes(tmp_path)
        assert result == []

    def test_returns_multiple_providers(self, tmp_path: Path) -> None:
        _write_provider_file(tmp_path / "a.py", "ProviderA")
        _write_provider_file(tmp_path / "b.py", "ProviderB")
        result = _collect_provider_classes(tmp_path)
        assert set(result) == {"ProviderA", "ProviderB"}


class TestCollectContractTestClasses:
    def test_detects_class_with_test_method(self, tmp_path: Path) -> None:
        f = tmp_path / "test_contract.py"
        _write_contract_test_file(f, "TestFooStalledStreamContract", has_test=True)
        result = _collect_contract_test_classes(f)
        assert result == {
            "TestFooStalledStreamContract": {
                "test_cancelled_consumer_waits_for_close_ack",
                "test_stalled_stream",
            }
        }

    def test_detects_class_without_test_method(self, tmp_path: Path) -> None:
        f = tmp_path / "test_contract.py"
        _write_contract_test_file(f, "TestFooStalledStreamContract", has_test=False)
        result = _collect_contract_test_classes(f)
        assert result == {"TestFooStalledStreamContract": set()}

    def test_returns_empty_dict_for_unreadable_file(self, tmp_path: Path) -> None:
        f = tmp_path / "nonexistent.py"
        result = _collect_contract_test_classes(f)
        assert result == {}

    def test_returns_empty_dict_for_syntax_error(self, tmp_path: Path) -> None:
        f = tmp_path / "broken.py"
        f.write_text("def (:\n", encoding="utf-8")
        result = _collect_contract_test_classes(f)
        assert result == {}

    def test_detects_async_test_method(self, tmp_path: Path) -> None:
        f = tmp_path / "test_contract.py"
        f.write_text(
            "class TestBar:\n    async def test_stalled(self): pass\n",
            encoding="utf-8",
        )
        result = _collect_contract_test_classes(f)
        assert result["TestBar"] == {"test_stalled"}


class TestMain:
    def _setup_dirs(self, tmp_path: Path) -> tuple[Path, Path]:
        providers_dir = tmp_path / "filomesa" / "infrastructure" / "providers"
        providers_dir.mkdir(parents=True)
        contract_dir = tmp_path / "tests" / "unit" / "infrastructure" / "providers"
        contract_dir.mkdir(parents=True)
        contract_file = contract_dir / "test_streaming_contract.py"
        return providers_dir, contract_file

    def test_returns_0_when_all_providers_have_contracts(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "my_provider.py", "MyProvider")
        _write_contract_test_file(contract_file, "TestMyProviderStalledStreamContract", has_test=True)

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 0

    def test_returns_1_when_provider_missing_contract(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "my_provider.py", "MyProvider")
        contract_file.write_text("class TestOtherThing:\n    def test_other(self): pass\n", encoding="utf-8")

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 1

    def test_returns_1_when_contract_class_is_empty(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "my_provider.py", "MyProvider")
        _write_contract_test_file(contract_file, "TestMyProviderStalledStreamContract", has_test=False)

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 1

    def test_returns_1_when_contract_missing_cancellation_safe_close(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "my_provider.py", "MyProvider")
        contract_file.write_text(
            "class TestMyProviderStalledStreamContract:\n    def test_stalled_stream(self): pass\n",
            encoding="utf-8",
        )

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 1

    def test_returns_2_when_providers_dir_missing(self, tmp_path: Path) -> None:
        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = Path("nonexistent/providers")
            mod.CONTRACT_TEST_FILE = Path("nonexistent/test.py")
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 2

    def test_returns_2_when_contract_file_missing(self, tmp_path: Path) -> None:
        providers_dir = tmp_path / "filomesa" / "infrastructure" / "providers"
        providers_dir.mkdir(parents=True)

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = Path("nonexistent/test_streaming_contract.py")
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 2

    def test_handler_tested_provider_matched_by_keyword(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "openai_compatible.py", "OpenAICompatibleProvider")
        _write_contract_test_file(contract_file, "TestOpenAICompatibleStalledStreamContract", has_test=True)

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 0

    def test_returns_1_when_one_matched_contract_class_missing_cancellation_safe_close(self, tmp_path: Path) -> None:
        providers_dir, contract_file = self._setup_dirs(tmp_path)
        _write_provider_file(providers_dir / "openai_compatible.py", "OpenAICompatibleProvider")
        contract_file.write_text(
            "class TestOpenAICompatibleSSEPathStalledStreamContract:\n"
            "    def test_stall_before_first_payload_sse(self): pass\n"
            "    def test_cancelled_consumer_waits_for_close_ack(self): pass\n"
            "\n"
            "class TestOpenAICompatibleJSONArrayPathStalledStreamContract:\n"
            "    def test_stall_before_first_payload_json_array(self): pass\n",
            encoding="utf-8",
        )

        import scripts.lint.py.providers.check_provider_contract_tests as mod

        orig_pd = mod.PROVIDERS_DIR
        orig_cf = mod.CONTRACT_TEST_FILE
        try:
            mod.PROVIDERS_DIR = providers_dir.relative_to(tmp_path)
            mod.CONTRACT_TEST_FILE = contract_file.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_provider_contract_tests._repo_root", return_value=tmp_path):
                result = main()
        finally:
            mod.PROVIDERS_DIR = orig_pd
            mod.CONTRACT_TEST_FILE = orig_cf
        assert result == 1
