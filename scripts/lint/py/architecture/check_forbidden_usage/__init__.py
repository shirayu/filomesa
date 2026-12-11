"""Forbidden usage checking modules."""
# lint: compat-export-ok - exposes the private _main implementation as a stable public API for test imports

from __future__ import annotations

# Re-export submodules
from ._main import (
    check_file,
    check_forbidden_usage,
    is_test_or_script_file,
    iter_python_files,
)
from .comment_checker import check_inline_ignore_comments
from .models import Violation
from .visitor import ForbiddenUsageVisitor

__all__ = [
    "check_file",
    "check_forbidden_usage",
    "check_inline_ignore_comments",
    "ForbiddenUsageVisitor",
    "is_test_or_script_file",
    "iter_python_files",
    "Violation",
]
