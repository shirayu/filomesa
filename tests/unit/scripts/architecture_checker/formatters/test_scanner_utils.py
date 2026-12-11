"""Tests for scanner utilities."""

from pathlib import Path

from scripts.packages.architecture_checker.formatters.scanner_utils import scan_files_for_transactions
from scripts.packages.architecture_checker.models.violations import TransactionPatternViolation


class TestScannerUtils:
    """Tests for scanner utility functions."""

    def test_scan_files_skips_std_stream_flush(self, tmp_path: Path) -> None:
        """Ensure stdout/stderr flush calls are ignored."""
        category = "Repositories"
        source = """import sys

def run(self):
    sys.stdout.flush()
    sys.stderr.flush()
    self._db.flush()
"""
        py_file = tmp_path / "module.py"
        py_file.write_text(source, encoding="utf-8")

        commit_counts = {category: 0}
        rollback_counts = {category: 0}
        flush_counts = {category: 0}
        transaction_violations: list[TransactionPatternViolation] = []

        scan_files_for_transactions(
            path=tmp_path,
            category=category,
            commit_counts=commit_counts,
            rollback_counts=rollback_counts,
            flush_counts=flush_counts,
            transaction_violations=transaction_violations,
            record_violations=True,
        )

        assert commit_counts[category] == 0
        assert rollback_counts[category] == 0
        assert flush_counts[category] == 1  # Only self._db.flush() counted
        assert len(transaction_violations) == 0

    def test_scan_files_records_flush_violations_for_disallowed_layers(self, tmp_path: Path) -> None:
        """Ensure flush calls are recorded when the layer forbids it."""
        category = "Presentation"
        source = """import sys

def run(self):
    sys.stdout.flush()
    sys.stderr.flush()
    self._db.flush()
"""
        py_file = tmp_path / "module.py"
        py_file.write_text(source, encoding="utf-8")

        commit_counts = {category: 0}
        rollback_counts = {category: 0}
        flush_counts = {category: 0}
        transaction_violations: list[TransactionPatternViolation] = []

        scan_files_for_transactions(
            path=tmp_path,
            category=category,
            commit_counts=commit_counts,
            rollback_counts=rollback_counts,
            flush_counts=flush_counts,
            transaction_violations=transaction_violations,
            record_violations=True,
        )

        assert commit_counts[category] == 0
        assert rollback_counts[category] == 0
        assert flush_counts[category] == 1  # Only self._db.flush() counted
        assert len(transaction_violations) == 1
        assert transaction_violations[0].method == "flush"
        assert transaction_violations[0].line_num == 6
        assert transaction_violations[0].code == "self._db.flush()"
